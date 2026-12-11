import io
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient

from app.main import app
from app.routes import skillforge_backup as route

TOKEN = "s" * 43
API = "/skillforge/backup/v1"
BACKUP = {
    "format": "skillforge-backup",
    "version": 1,
    "exportedAt": "2026-12-11T01:00:00Z",
    "data": {key: [] for key in route.BACKUP_STORES},
}
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Origin": route.SKILLFORGE_ORIGIN}


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setenv("SKILLFORGE_BACKUP_BUCKET", "configured-bucket")
    monkeypatch.setenv("SKILLFORGE_BACKUP_TOKEN", TOKEN)
    monkeypatch.setenv("APP_ACCESS_TOKEN", "a" * 43)
    s3 = Mock()
    monkeypatch.setattr(route.boto3, "client", Mock(return_value=s3))
    return s3


def test_backup_round_trip_uses_only_the_configured_key(s3):
    client = TestClient(app)
    response = client.post(API, headers=HEADERS, json=BACKUP)
    assert response.status_code == 204
    request = s3.put_object.call_args.kwargs
    assert request["Bucket"] == "configured-bucket"
    assert request["Key"] == route.OBJECT_KEY
    assert request["CacheControl"] == "no-store"
    s3.get_object.return_value = {"Body": io.BytesIO(request["Body"])}
    response = client.get(API, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == BACKUP
    assert response.headers["cache-control"] == "no-store"
    s3.get_object.assert_called_once_with(
        Bucket="configured-bucket", Key=route.OBJECT_KEY, Range=f"bytes=0-{route.MAX_BYTES}",
    )
    assert client.get("/status", headers=HEADERS).status_code == 401


def test_unauthorized_and_malformed_requests_do_not_touch_s3(s3, monkeypatch):
    client = TestClient(app)
    assert client.post(API, json=BACKUP).status_code == 401
    assert client.post(API, headers={"Authorization": "Bearer " + ("a" * 43)}, json=BACKUP).status_code == 401
    assert client.post(API, headers={**HEADERS, "Origin": "https://example.org"}, json=BACKUP).status_code == 403
    assert client.get(API + "?key=other", headers=HEADERS).status_code == 403
    assert client.post(API, headers=HEADERS, json={**BACKUP, "version": True}).status_code == 400
    assert client.post(API, headers=HEADERS, json={**BACKUP, "version": 2}).status_code == 400
    assert client.post(API, headers=HEADERS, content=b"wrong").status_code == 415
    assert client.post(API, headers={**HEADERS, "Content-Type": "application/json"}, content=b"{" * (route.MAX_BYTES + 1)).status_code == 413
    monkeypatch.delenv("SKILLFORGE_BACKUP_TOKEN")
    assert client.get(API, headers=HEADERS).status_code == 503
    route.boto3.client.assert_not_called()
    s3.put_object.assert_not_called()


def test_storage_failure_does_not_expose_bucket_diagnostics(s3):
    client = TestClient(app)
    s3.get_object.side_effect = ClientError({"Error": {"Code": "AccessDenied", "Message": "internal bucket"}}, "GetObject")
    response = client.get(API, headers=HEADERS)
    assert response.status_code == 503
    assert "internal bucket" not in response.text
    s3.get_object.side_effect = None
    s3.get_object.return_value = {"Body": io.BytesIO(b"x" * (route.MAX_BYTES + 1))}
    assert client.get(API, headers=HEADERS).status_code == 502
