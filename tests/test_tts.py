import base64
from unittest.mock import Mock

import pytest

from fastapi.testclient import TestClient

from app.main import app
from app.services import tts


client = TestClient(app)


def test_tts_status_reports_mistral_configuration(monkeypatch):
    monkeypatch.setenv("MISTRAL_TTS_ENABLED", "true")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setenv("MISTRAL_TTS_MODEL", "voxtral-mini-tts-2603")

    status = tts.tts_status()

    assert status["provider"] == "mistral"
    assert status["enabled"] is True
    assert status["state"] == "ready"
    assert status["model"] == "voxtral-mini-tts-2603"
    assert status["voice_configured"] is True
    assert status["response_format"] == "mp3"


def test_generate_mistral_speech_decodes_audio(monkeypatch):
    audio = b"fake-mp3"
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"audio_data": base64.b64encode(audio).decode("ascii")}

    class FakeClient:
        def __init__(self, timeout, trust_env):
            captured["timeout"] = timeout
            captured["trust_env"] = trust_env

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def post(self, url, headers, json):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return FakeResponse()

    monkeypatch.setenv("MISTRAL_TTS_ENABLED", "true")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(tts.httpx, "Client", FakeClient)

    result = tts.generate_mistral_speech("Hello from the assistant.")

    assert result["audio"] == audio
    assert result["media_type"] == "audio/mpeg"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    assert captured["json"]["model"] == "voxtral-mini-tts-2603"
    assert captured["json"]["input"] == "Hello from the assistant."
    assert captured["json"]["response_format"] == "mp3"
    assert captured["json"]["voice_id"] == "gb_oliver_confident"
    assert captured["trust_env"] is False


def test_tts_route_returns_audio(monkeypatch):
    monkeypatch.setenv("MISTRAL_TTS_ENABLED", "true")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(
        "app.routes.tts.generate_mistral_speech",
        lambda text: {
            "audio": b"audio-bytes",
            "media_type": "audio/mpeg",
            "response_format": "mp3",
        },
    )

    response = client.post("/tts/speech", json={"text": "Read this."})

    assert response.status_code == 200
    assert response.content == b"audio-bytes"
    assert response.headers["content-type"] == "audio/mpeg"

@pytest.mark.parametrize(("opt_in", "key", "state"), [
    (None, "synthetic-key", "disabled"),
    ("false", "synthetic-key", "disabled"),
    ("typo", "synthetic-key", "disabled"),
    ("true", "", "not_configured"),
])
def test_live_speech_cannot_reach_the_provider(monkeypatch, opt_in, key, state):
    monkeypatch.delenv("MISTRAL_TTS_ENABLED", raising=False)
    if opt_in is not None:
        monkeypatch.setenv("MISTRAL_TTS_ENABLED", opt_in)
    monkeypatch.setattr(tts, "MISTRAL_API_KEY", "")
    monkeypatch.setenv("MISTRAL_API_KEY", key)
    transport = Mock(side_effect=AssertionError("Unexpected provider call"))
    monkeypatch.setattr(tts.httpx, "Client", transport)

    status = client.get("/tts/status").json()
    assert status["state"] == state
    assert status["enabled"] is False
    assert status["configured"] is bool(key)
    assert client.get("/status").json()["live_tts_state"] == state

    with pytest.raises(tts.TextToSpeechError):
        tts.generate_mistral_speech("Synthetic text.")
    assert client.post("/tts/speech", json={"text": "Synthetic text."}).status_code == 503
    transport.assert_not_called()
