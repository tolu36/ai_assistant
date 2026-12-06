from importlib.util import module_from_spec, spec_from_file_location
from unittest.mock import Mock

import boto3
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
import pytest

import config
from app import aws_lambda, main

client = TestClient(main.app)
TEST_TOKEN = "synthetic-app-token"
TEST_PREFERENCES = {"finance_watchlist": ["TEST"]}


def test_private_api_requires_token_when_configured(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_TOKEN", "test-token")

    response = client.get("/status")

    assert response.status_code == 401
    assert response.json()["detail"] == "App access token is required."


def test_private_api_accepts_app_token_header(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_TOKEN", "test-token")

    response = client.get("/status", headers={"X-App-Token": "test-token"})

    assert response.status_code == 200


def test_public_shell_does_not_require_token(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_TOKEN", "test-token")

    response = client.get("/")

    assert response.status_code == 200


def test_cori_worker_is_public_and_its_connections_are_same_origin(monkeypatch):
    monkeypatch.setenv("APP_ACCESS_TOKEN", "test-token")

    worker = client.get("/cori-worker.js?v=cori-medium-v1")

    assert worker.status_code == 200
    assert worker.headers["content-type"].startswith("application/javascript")
    assert "connect-src 'self'" in worker.headers["content-security-policy"]
    assert client.get("/_cori/cori-medium-v1/cori.onnx").status_code == 404
    assert client.get("/brief/history/42").status_code == 401


@pytest.fixture
def hosted_config(monkeypatch, tmp_path):
    monkeypatch.setenv("SECRETS_PROVIDER", "ssm")
    monkeypatch.setattr("app.services.preferences.PREFERENCES_DB_PATH", str(tmp_path / "preferences.db"))
    for name in (
        "MISTRAL_API_KEY", "SMTP_PASSWORD", "PUSH_VAPID_PUBLIC_KEY", "PUSH_VAPID_PRIVATE_KEY",
        "BRIEF_AUDIO_OBJECT_ACCESS_KEY_ID", "BRIEF_AUDIO_OBJECT_SECRET_ACCESS_KEY",
        "CLOUDFLARE_R2_ACCESS_KEY_ID", "CLOUDFLARE_R2_SECRET_ACCESS_KEY",
    ):
        monkeypatch.delenv(name, raising=False)

    def load(parameter):
        def get_parameter(*, Name, WithDecryption):
            assert WithDecryption is True
            if Name.rsplit("/", 1)[-1] == "app_access_token":
                if isinstance(parameter, Exception):
                    raise parameter
                return {"Parameter": {"Value": parameter}}
            raise ClientError({"Error": {"Code": "ParameterNotFound"}}, "GetParameter")

        ssm = Mock(get_parameter=get_parameter)
        monkeypatch.setattr(boto3, "client", Mock(return_value=ssm))
        spec = spec_from_file_location("hosted_test_config", config.__file__)
        loaded = module_from_spec(spec)
        spec.loader.exec_module(loaded)
        monkeypatch.setattr(main, "config", loaded)
        return loaded

    return load


@pytest.mark.parametrize("parameter", [
    ClientError({"Error": {"Code": "ParameterNotFound"}}, "GetParameter"),
    ClientError({"Error": {"Code": "AccessDeniedException", "Message": "synthetic diagnostic"}}, "GetParameter"),
    "",
    " \t ",
    None,
    123,
    "invalid\nvalue",
    "invalid-é",
], ids=["missing", "inaccessible", "empty", "whitespace", "null", "number", "control", "non-ascii"])
def test_required_hosted_token_failures_block_private_requests(hosted_config, parameter, caplog, tmp_path):
    loaded = hosted_config(parameter)
    assert loaded.secrets_configured()["app_access_token"] is False

    for method in ("GET", "POST", "OPTIONS"):
        response = client.request(
            method, "/preferences", headers={"X-App-Token": TEST_TOKEN}, json=TEST_PREFERENCES,
        )
        assert response.status_code == 503
        assert response.json() == {"detail": "Application authentication is unavailable."}
    assert not (tmp_path / "preferences.db").exists()
    assert "synthetic diagnostic" not in caplog.text


def test_private_route_groups_and_public_shell_when_auth_is_unavailable(hosted_config):
    hosted_config(None)
    for method, path in [
        ("GET", "/brief/history"), ("GET", "/llm/status"), ("GET", "/status"),
        ("POST", "/schedule/propose"), ("POST", "/tts/speech"), ("POST", "/notifications/subscribe"),
    ]:
        assert client.request(method, path).status_code == 503
    for path in ("/", "/manifest.webmanifest", "/service-worker.js", "/static/app.js"):
        assert client.get(path).status_code == 200


def test_hosted_auth_preserves_reads_and_writes_with_optional_secrets_absent(hosted_config):
    loaded = hosted_config(TEST_TOKEN)
    assert loaded.MISTRAL_API_KEY == loaded.SMTP_PASSWORD == ""
    assert loaded.BRIEF_AUDIO_OBJECT_ACCESS_KEY_ID == loaded.BRIEF_AUDIO_OBJECT_SECRET_ACCESS_KEY == ""
    assert loaded.secrets_configured()["app_access_token"] is True

    for headers in ({}, {"X-App-Token": "wrong"}, {"Authorization": "Bearer wrong"},
                    {"X-App-Token": b"\xe9"}):
        assert client.get("/preferences", headers=headers).status_code == 401
        assert client.post("/preferences", headers=headers, json=TEST_PREFERENCES).status_code == 401
    response = client.post("/preferences", headers={"Authorization": f"Bearer {TEST_TOKEN}"}, json=TEST_PREFERENCES)
    assert response.status_code == 200
    response = client.get("/preferences", headers={"X-App-Token": TEST_TOKEN})
    assert response.status_code == 200
    assert response.json()["finance_watchlist"] == TEST_PREFERENCES["finance_watchlist"]


def test_blank_environment_override_keeps_hosted_auth_closed(hosted_config, monkeypatch):
    hosted_config(TEST_TOKEN)
    monkeypatch.setenv("APP_ACCESS_TOKEN", " ")
    assert client.get("/preferences", headers={"X-App-Token": TEST_TOKEN}).status_code == 503


def test_hosted_environment_token_is_supported(hosted_config, monkeypatch):
    monkeypatch.setenv("APP_ACCESS_TOKEN", TEST_TOKEN)
    hosted_config(ClientError({"Error": {"Code": "AccessDeniedException"}}, "GetParameter"))
    assert client.get("/preferences", headers={"X-App-Token": TEST_TOKEN}).status_code == 200


@pytest.mark.parametrize("marker", ["AWS_LAMBDA_FUNCTION_NAME", "STORAGE_PROVIDER"])
def test_env_secrets_alone_do_not_allow_unauthenticated_hosted_access(monkeypatch, marker):
    monkeypatch.setattr(config, "SECRETS_PROVIDER", "env")
    monkeypatch.setenv(marker, "synthetic-lambda" if marker == "AWS_LAMBDA_FUNCTION_NAME" else "dynamodb")
    assert client.get("/preferences").status_code == 503


def test_local_development_can_use_private_routes_without_a_token(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "SECRETS_PROVIDER", "env")
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    monkeypatch.setenv("APP_ACCESS_TOKEN", "")
    monkeypatch.setattr("app.services.preferences.PREFERENCES_DB_PATH", str(tmp_path / "preferences.db"))
    assert client.post("/preferences", json=TEST_PREFERENCES).status_code == 200
    assert client.get("/preferences").json()["finance_watchlist"] == TEST_PREFERENCES["finance_watchlist"]


def test_scheduler_dispatch_is_independent_of_http_auth(hosted_config, monkeypatch):
    hosted_config(ClientError({"Error": {"Code": "AccessDeniedException"}}, "GetParameter"))
    prepared = {"status": "prepared", "history_id": "synthetic-brief"}
    prepare = Mock(return_value=prepared)
    monkeypatch.setattr(aws_lambda, "_prepare_morning_brief", prepare)
    event = {"source": "aws.scheduler", "detail": {"action": "prepare_morning_brief"}}
    assert aws_lambda.handler(event, None) == {"statusCode": 200, "body": prepared}
    prepare.assert_called_once_with()
