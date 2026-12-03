from base64 import b64encode
from unittest.mock import Mock
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.services import brief_audio, brief_generator, push_notifications, tts
from app import aws_lambda


@pytest.fixture(autouse=True)
def isolated_storage(monkeypatch, tmp_path):
    monkeypatch.setenv("NOTIFICATION_DB_PATH", str(tmp_path / "push.db"))
    monkeypatch.setenv("BRIEF_HISTORY_DB_PATH", str(tmp_path / "brief.db"))
    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(tmp_path / "audio"))
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")
    monkeypatch.setattr(aws_lambda, "MORNING_BRIEF_EMAIL_ENABLED", False)


def test_send_morning_brief_skips_email_when_disabled(monkeypatch):
    saved = {
        "id": "brief-1",
        "brief": {
            "date": "2026-05-14",
            "news": [],
            "sports": [],
            "finance": [],
        },
    }
    notified = []

    monkeypatch.setattr(aws_lambda, "MORNING_BRIEF_EMAIL_ENABLED", False)
    monkeypatch.setattr(aws_lambda, "_latest_prepared_morning_brief", lambda: saved)
    monkeypatch.setattr(
        aws_lambda,
        "brief_audio_status",
        lambda brief_id: {"available": True, "status": "ready"},
    )
    monkeypatch.setattr(
        aws_lambda,
        "send_morning_brief_email",
        lambda brief: (_ for _ in ()).throw(AssertionError("email should be disabled")),
    )
    monkeypatch.setattr(
        aws_lambda,
        "notify_morning_brief_ready",
        lambda brief, brief_id: notified.append((brief, brief_id))
        or {"status": "sent", "sent": 1},
    )

    result = aws_lambda._send_morning_brief()

    assert result["email"] == {"status": "disabled"}
    assert result["audio_status"] == {"available": True, "status": "ready"}
    assert notified[0][1] == "brief-1"


def test_send_morning_brief_still_allows_email_when_enabled(monkeypatch):
    saved = {
        "id": "brief-1",
        "brief": {
            "date": "2026-05-14",
            "news": [],
            "sports": [],
            "finance": [],
        },
    }

    monkeypatch.setattr(aws_lambda, "MORNING_BRIEF_EMAIL_ENABLED", True)
    monkeypatch.setattr(aws_lambda, "_latest_prepared_morning_brief", lambda: saved)
    monkeypatch.setattr(
        aws_lambda,
        "brief_audio_status",
        lambda brief_id: {"available": True, "status": "ready"},
    )
    monkeypatch.setattr(
        aws_lambda,
        "send_morning_brief_email",
        lambda brief: {"status": "sent"},
    )
    monkeypatch.setattr(
        aws_lambda,
        "notify_morning_brief_ready",
        lambda brief, brief_id: {"status": "sent", "sent": 1},
    )

    result = aws_lambda._send_morning_brief()

    assert result["email"] == {"status": "sent"}
    assert result["notification"] == {"status": "sent", "sent": 1}


@pytest.mark.parametrize("failure", ["missing_key", "disabled", "402", "timeout", "r2_cleanup", "r2_write"])
def test_preparation_audio_failure_still_delivers_saved_text(monkeypatch, failure):
    day = aws_lambda.datetime.now(ZoneInfo(aws_lambda.TIMEZONE)).date().isoformat()
    generate = Mock(return_value={"date": day, "news": ["Synthetic story"]})
    monkeypatch.setattr(aws_lambda, "generate_morning_brief", generate)
    monkeypatch.setenv("MORNING_BRIEF_PREGENERATE_AUDIO", str(failure != "disabled"))
    monkeypatch.setattr(tts, "MISTRAL_API_KEY", "")
    monkeypatch.setenv("MISTRAL_API_KEY", "" if failure == "missing_key" else "test")
    response = httpx.Response(402, request=httpx.Request("POST", "https://example.invalid"))
    if failure == "r2_write":
        response = httpx.Response(200, request=response.request, json={
            "audio_data": b64encode(b"synthetic").decode("ascii")
        })
    provider = Mock(
        side_effect=httpx.ReadTimeout("timeout") if failure == "timeout" else None,
        return_value=response,
    )
    monkeypatch.setattr(tts.httpx.Client, "post", provider)
    if failure.startswith("r2_"):
        client = Mock()
        client.list_objects_v2.return_value = {}
        client.get_object.side_effect = OSError()
        client.put_object.side_effect = OSError()
        if failure == "r2_cleanup":
            client.list_objects_v2.side_effect = OSError()
        monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "test-bucket")
        monkeypatch.setattr(brief_audio, "_object_client", lambda: client)
    prepared = aws_lambda._prepare_morning_brief()
    assert not prepared["audio_status"]["available"]
    assert provider.call_count == int(failure in ("402", "timeout", "r2_write"))
    tts_calls = Mock(side_effect=AssertionError)
    monkeypatch.setattr(aws_lambda, "ensure_brief_audio", tts_calls)
    notify = Mock(return_value={"status": "sent", "sent": 1})
    monkeypatch.setattr(aws_lambda, "notify_morning_brief_ready", notify)
    result = aws_lambda._send_morning_brief()
    assert result["status"] == "sent"
    assert notify.call_args.args[1] == result["history_id"] == prepared["history_id"]
    assert notify.call_args.args[0]["news"] == ["Synthetic story"]
    generate.assert_called_once()
    tts_calls.assert_not_called()
    assert provider.call_count == int(failure in ("402", "timeout", "r2_write"))


def test_missed_preparation_saves_once_and_retries_only_failed_recipients(monkeypatch):
    remote_calls = Mock(side_effect=AssertionError)
    for name in ("_open_url", "fetch_rss_headlines", "fetch_rss_items", "_llm_daily_note", "generate_llm_text"):
        monkeypatch.setattr(brief_generator, name, remote_calls)
    monkeypatch.setattr(brief_generator, "load_preferences", lambda: {
        "sports_interests": [], "sports_teams": [], "finance_watchlist": ["TEST"],
        "finance_topics": ["example"],
    })
    monkeypatch.setattr(aws_lambda, "generate_morning_brief", Mock(side_effect=AssertionError))
    monkeypatch.setattr(aws_lambda, "ensure_brief_audio", Mock(side_effect=AssertionError))
    monkeypatch.setattr(aws_lambda, "MORNING_BRIEF_EMAIL_ENABLED", True)
    email = Mock(return_value={"status": "sent"})
    monkeypatch.setattr(aws_lambda, "send_morning_brief_email", email)
    monkeypatch.setenv("PUSH_VAPID_PUBLIC_KEY", "test")
    monkeypatch.setenv("PUSH_VAPID_PRIVATE_KEY", "test")
    for name in ("one", "two"):
        push_notifications.save_push_subscription({
            "endpoint": "https://example.invalid/" + name, "keys": {"auth": "a", "p256dh": "b"}
        })

    attempts = []

    def push(subscription, payload):
        endpoint = subscription["endpoint"]
        attempts.append((endpoint, payload))
        if endpoint.endswith("/two") and sum(e == endpoint for e, _ in attempts) == 1:
            return {"status": "failed", "status_code": 503}
        return {"status": "sent"}

    monkeypatch.setattr(push_notifications, "_send_web_push", push)
    cache = Mock(side_effect=OSError)
    monkeypatch.setattr(aws_lambda, "brief_audio_status", cache)
    event = {"source": "aws.scheduler"}
    with pytest.raises(RuntimeError, match="push failed"):
        aws_lambda.handler(event, None)
    cache.assert_not_called()
    retry = aws_lambda.handler(event, None)["body"]
    assert retry["notification"]["sent"] == retry["notification"]["already_sent"] == 1
    assert retry["audio_status"]["status"] == "error"
    assert aws_lambda.handler(event, None)["body"]["status"] == "already_sent"
    assert len(attempts) == 3
    assert len(aws_lambda.list_morning_briefs()) == 1
    saved = aws_lambda.get_morning_brief(retry["history_id"])
    assert saved["brief"]["notices"][0]["title"] == "Live headlines unavailable"
    assert {p["url"] for _, p in attempts} == {f"/?brief_id={saved['id']}"}
    assert {p["tag"] for _, p in attempts} == {f"morning-brief-{saved['brief_date']}"}
    email.assert_called_once()
    remote_calls.assert_not_called()


def test_save_failure_prevents_delivery(monkeypatch):
    monkeypatch.setattr(aws_lambda, "generate_recovery_brief", lambda: {})
    monkeypatch.setattr(aws_lambda, "save_morning_brief", Mock(side_effect=OSError("save failed")))
    notify = Mock()
    monkeypatch.setattr(aws_lambda, "notify_morning_brief_ready", notify)
    with pytest.raises(OSError, match="save failed"):
        aws_lambda._send_morning_brief()
    notify.assert_not_called()
