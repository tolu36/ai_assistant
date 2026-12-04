import json
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError
from fastapi.testclient import TestClient

from app.main import app
from app.services import brief_history, tts

from app.services import brief_audio


def _sample_brief():
    return {
        "date": "2026-05-12",
        "daily_quote": [
            {
                "summary": "Protect your attention.",
                "reflection": "Name one thing you are grateful for today.",
            }
        ],
        "news": [
            {
                "title": "Market opens higher",
                "summary": "Investors are watching inflation data.",
            }
        ],
        "sports": ["Sports: No team-specific headlines found right now."],
        "finance": [
            {
                "title": "Bond yields move",
                "summary": "Rate-sensitive ETFs are in focus.",
                "section": "market_watch",
            }
        ],
    }


def test_generate_brief_audio_writes_section_manifest(monkeypatch):
    audio_root = Path("data") / "test_brief_audio" / uuid.uuid4().hex
    calls = []

    def fake_generate_speech(text):
        calls.append(text)
        return {
            "audio": f"audio-{len(calls)}".encode("ascii"),
            "media_type": "audio/mpeg",
            "response_format": "mp3",
        }

    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(audio_root))
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")
    monkeypatch.setenv("MISTRAL_TTS_ENABLED", "true")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(brief_audio, "generate_mistral_speech", fake_generate_speech)

    try:
        manifest = brief_audio.generate_brief_audio(_sample_brief(), "brief/1")

        assert manifest["brief_id"] == "brief/1"
        assert set(manifest["tracks"]) == {"daily_quote", "news", "sports", "finance"}
        assert manifest["tracks"]["news"]["chunks"][0]["filename"] == "news-001.mp3"
        assert len(calls) == 4

        chunk = brief_audio.get_brief_audio_chunk("brief/1", "news", 1)
        assert chunk is not None
        assert chunk["path"].read_bytes() == b"audio-2"
        assert chunk["metadata"]["media_type"] == "audio/mpeg"
    finally:
        shutil.rmtree(audio_root, ignore_errors=True)


def test_ensure_brief_audio_skips_when_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("MORNING_BRIEF_PREGENERATE_AUDIO", "false")
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")

    result = brief_audio.ensure_brief_audio(_sample_brief(), "brief-1")

    assert result == {"available": False, "status": "missing"}


def test_cleanup_expired_brief_audio_removes_old_directories(monkeypatch):
    audio_root = Path("data") / "test_brief_audio" / uuid.uuid4().hex
    old_dir = audio_root / "old"
    new_dir = audio_root / "new"
    old_dir.mkdir(parents=True)
    new_dir.mkdir(parents=True)

    old_manifest = {
        "created_at": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat(),
        "tracks": {},
    }
    new_manifest = {
        "created_at": (datetime.now(timezone.utc) - timedelta(days=2)).isoformat(),
        "tracks": {},
    }
    (old_dir / "manifest.json").write_text(json.dumps(old_manifest), encoding="utf-8")
    (new_dir / "manifest.json").write_text(json.dumps(new_manifest), encoding="utf-8")

    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(audio_root))
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")

    try:
        result = brief_audio.cleanup_expired_brief_audio(retention_days=7)

        assert result == {"deleted": 1, "kept": 1}
        assert not old_dir.exists()
        assert new_dir.exists()
    finally:
        shutil.rmtree(audio_root, ignore_errors=True)


def test_generate_brief_audio_can_use_object_storage(monkeypatch):
    objects = {}

    class FakeBody:
        def __init__(self, body):
            self.body = body

        def read(self):
            return self.body

    class FakeObjectClient:
        def put_object(self, Bucket, Key, Body, ContentType):
            objects[(Bucket, Key)] = {
                "body": Body,
                "content_type": ContentType,
            }

        def get_object(self, Bucket, Key):
            if (Bucket, Key) not in objects:
                raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
            item = objects[(Bucket, Key)]
            return {"Body": FakeBody(item["body"])}

    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "audio-bucket")
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_PREFIX", "brief-audio")
    monkeypatch.setenv("MISTRAL_TTS_ENABLED", "true")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(brief_audio, "_object_client", lambda: FakeObjectClient())
    monkeypatch.setattr(
        brief_audio,
        "generate_mistral_speech",
        lambda text: {
            "audio": b"object-audio",
            "media_type": "audio/mpeg",
            "response_format": "mp3",
        },
    )

    manifest = brief_audio.generate_brief_audio(_sample_brief(), "brief-1")
    loaded = brief_audio.load_brief_audio_manifest("brief-1")
    chunk = brief_audio.get_brief_audio_chunk("brief-1", "news", 1)

    assert manifest["brief_id"] == "brief-1"
    assert loaded["brief_id"] == "brief-1"
    assert chunk["audio"] == b"object-audio"
    assert ("audio-bucket", "brief-audio/brief-1/manifest.json") in objects


def test_cleanup_expired_brief_audio_removes_old_object_storage_items(monkeypatch):
    deleted = []
    now = datetime.now(timezone.utc)
    objects = [
        {
            "Key": "brief-audio/10/news-001.mp3",
            "LastModified": now - timedelta(days=8),
        },
        {
            "Key": "brief-audio/15/news-001.mp3",
            "LastModified": now - timedelta(days=2),
        },
    ]

    class FakeObjectClient:
        def list_objects_v2(self, **kwargs):
            assert kwargs["Bucket"] == "audio-bucket"
            assert kwargs["Prefix"] == "brief-audio/"
            return {"Contents": objects, "IsTruncated": False}

        def delete_object(self, Bucket, Key):
            deleted.append((Bucket, Key))

    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "audio-bucket")
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_PREFIX", "brief-audio")
    monkeypatch.setattr(brief_audio, "_object_client", lambda: FakeObjectClient())

    result = brief_audio.cleanup_expired_brief_audio(retention_days=7)

    assert result == {"deleted": 1, "kept": 1}
    assert deleted == [("audio-bucket", "brief-audio/10/news-001.mp3")]


def test_object_endpoint_url_ignores_bucket_path(monkeypatch):
    monkeypatch.setenv(
        "BRIEF_AUDIO_OBJECT_ENDPOINT_URL",
        "https://example-account.r2.cloudflarestorage.com/audio-bucket",
    )

    assert (
        brief_audio._object_endpoint_url()
        == "https://example-account.r2.cloudflarestorage.com"
    )


def test_cache_cleanup_uses_brief_creation_time_and_scopes_deletes(monkeypatch):
    now = datetime(2026, 3, 14, 15, 30, tzinfo=timezone.utc)
    old = "brief-audio/2026-03-07T153000_0000"
    recent = "brief-audio/2026-03-07T153000-000001_0000"
    keys = [
        f"{old}/manifest.json",
        f"{old}/news-001.mp3",
        f"{old}/unrelated.txt",
        f"{recent}/news-001.mp3",
        "brief-audio/unrelated/manifest.json",
        "other/123/manifest.json",
    ]
    cache = Mock()
    cache.list_objects_v2.side_effect = [
        {"Contents": [{"Key": key, "LastModified": now} for key in keys[:1]],
         "IsTruncated": True, "NextContinuationToken": "synthetic-page"},
        {"Contents": [{"Key": key, "LastModified": now} for key in keys[1:]]},
    ]
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "audio-bucket")
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_PREFIX", "brief-audio")
    monkeypatch.setattr(brief_audio, "_object_client", lambda: cache)
    monkeypatch.setattr(brief_audio, "utc_now", lambda: now)

    assert brief_audio.cleanup_expired_brief_audio() == {"deleted": 2, "kept": 4}
    assert [call.kwargs["Key"] for call in cache.delete_object.call_args_list] == keys[:2]
    assert cache.list_objects_v2.call_args.kwargs["ContinuationToken"] == "synthetic-page"
    cache.reset_mock()
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_PREFIX", "")
    assert brief_audio.cleanup_expired_brief_audio() == {"deleted": 0, "kept": 0}
    cache.list_objects_v2.assert_not_called()


def test_expired_brief_is_hidden_before_any_audio_access(monkeypatch, tmp_path):
    monkeypatch.setenv("BRIEF_HISTORY_DB_PATH", str(tmp_path / "history.db"))
    created = datetime(2026, 3, 7, 15, 30, tzinfo=timezone.utc)
    now = created
    monkeypatch.setattr(brief_history, "utc_now", lambda: now)
    saved = brief_history.save_morning_brief(_sample_brief())
    client = TestClient(app)
    text_path = f"/brief/history/{saved['id']}?include_audio_status=false"
    audio_path = f"/tts/brief/{saved['id']}"
    manifest = Mock(return_value={"tracks": {}})
    monkeypatch.setattr("app.routes.tts.load_brief_audio_manifest", manifest)
    for name in ("get_brief_audio_chunk", "generate_brief_audio"):
        monkeypatch.setattr("app.routes.tts." + name, Mock(side_effect=AssertionError("Audio accessed")))

    now += timedelta(hours=168, microseconds=-1)
    assert client.get(text_path).status_code == 200
    assert len(client.get("/brief/history").json()) == 1
    assert client.get(audio_path).status_code == 200
    now += timedelta(microseconds=1)
    assert client.get(text_path).status_code == 404
    assert client.get("/brief/history").json() == []
    assert client.get(audio_path).status_code == 404
    assert client.get(f"{audio_path}/news/1").status_code == 404
    assert client.post(audio_path).status_code == 404
    manifest.assert_called_once_with(str(saved["id"]))


def test_dynamodb_audio_uses_the_brief_clock_without_extra_table_reads(monkeypatch):
    created = datetime(2026, 3, 7, 15, 30, 0, 123456, tzinfo=timezone.utc)
    now = created + timedelta(hours=168, microseconds=-1)
    monkeypatch.setenv("STORAGE_PROVIDER", "dynamodb")
    monkeypatch.setenv("APP_ACCESS_TOKEN", "synthetic-app-token")
    monkeypatch.setattr("app.routes.tts.utc_now", lambda: now)
    read = Mock(side_effect=AssertionError("Unexpected DynamoDB read"))
    monkeypatch.setattr("app.routes.tts.get_saved_morning_brief", read)
    chunk = Mock(return_value={"audio": b"cached", "metadata": {}})
    monkeypatch.setattr("app.routes.tts.get_brief_audio_chunk", chunk)
    client = TestClient(app)
    client.headers["X-App-Token"] = "synthetic-app-token"
    url = "/tts/brief/2026-03-07T153000-123456%2B0000/news/1"

    assert client.get(url).content == b"cached"
    now += timedelta(microseconds=1)
    assert client.get(url).status_code == 404
    read.assert_not_called()
    chunk.assert_called_once()


def test_existing_manifest_is_available_without_credentials(monkeypatch, tmp_path):
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.setattr(tts, "MISTRAL_API_KEY", "")
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")
    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("MORNING_BRIEF_PREGENERATE_AUDIO", "true")
    directory = tmp_path / "prepared"
    directory.mkdir()
    manifest = {"tracks": {"news": {"chunks": [{"index": 1, "filename": "news.mp3"}]}}}
    (directory / "manifest.json").write_text(json.dumps(manifest))
    (directory / "news.mp3").write_bytes(b"cached")
    assert brief_audio.ensure_brief_audio({}, "prepared")["available"]
    assert brief_audio.generate_brief_audio({}, "prepared") == manifest
    assert brief_audio.get_brief_audio_chunk("prepared", "news", 1)["path"].read_bytes() == b"cached"

@pytest.mark.parametrize("object_storage", [False, True])
def test_legacy_cache_reads_with_no_live_credentials(monkeypatch, tmp_path, object_storage):
    monkeypatch.delenv("MISTRAL_TTS_ENABLED", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.setattr(tts, "MISTRAL_API_KEY", "")
    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "synthetic" if object_storage else "")
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_PREFIX", "brief-audio")
    manifest = {
        "provider": "mistral",
        "tracks": {"news": {"chunks": [{"index": 1, "filename": "news-001.mp3"}]}},
    }
    files = {"manifest.json": json.dumps(manifest).encode(), "news-001.mp3": b"synthetic audio"}
    if object_storage:
        def get_object(Bucket, Key):
            assert Bucket == "synthetic"
            folder, filename = Key.rsplit("/", 1)
            assert folder == "brief-audio/42"
            return {"Body": BytesIO(files[filename])}

        monkeypatch.setattr(brief_audio, "_object_client", lambda: Mock(get_object=get_object))
    else:
        directory = tmp_path / "42"
        directory.mkdir()
        for filename, content in files.items():
            (directory / filename).write_bytes(content)
    monkeypatch.setattr("app.routes.tts.get_saved_morning_brief", lambda id: {"brief": {}})
    provider = Mock(side_effect=AssertionError("Unexpected provider call"))
    monkeypatch.setattr(tts.httpx, "Client", provider)
    monkeypatch.setenv("APP_ACCESS_TOKEN", "synthetic-app-token")
    client = TestClient(app)
    assert client.get("/tts/brief/42").status_code == 401
    assert client.get("/tts/brief/42/news/1").status_code == 401
    client.headers["X-App-Token"] = "synthetic-app-token"

    for response in (client.get("/tts/brief/42"), client.post("/tts/brief/42")):
        assert response.status_code == 200
        url = response.json()["tracks"]["news"]["chunks"][0]["url"]
        assert url == "/tts/brief/42/news/1"
        chunk = client.get(url)
        assert chunk.status_code == 200
        assert chunk.headers["content-type"] == "audio/mpeg"
        assert chunk.headers["cache-control"] == "private, no-store"
        assert chunk.content == files["news-001.mp3"]
    provider.assert_not_called()


@pytest.mark.parametrize(("opt_in", "prebuild", "key"), [
    (None, None, "synthetic-key"),
    (None, "true", "synthetic-key"),
    ("true", "true", ""),
    ("true", None, "synthetic-key"),
])
def test_brief_prebuild_does_not_generate_without_both_opt_ins(
    monkeypatch, tmp_path, opt_in, prebuild, key,
):
    from fastapi import BackgroundTasks
    from app.routes import brief

    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")
    monkeypatch.setattr(tts, "MISTRAL_API_KEY", "")
    monkeypatch.setenv("MISTRAL_API_KEY", key)
    for flag, value in [
        ("MISTRAL_TTS_ENABLED", opt_in),
        ("MORNING_BRIEF_PREGENERATE_AUDIO", prebuild),
    ]:
        monkeypatch.delenv(flag, raising=False)
        if value:
            monkeypatch.setenv(flag, value)
    read_text = _sample_brief()
    provider = Mock(side_effect=AssertionError("Unexpected provider call"))
    monkeypatch.setattr(brief_audio, "generate_mistral_speech", provider)

    tasks = BackgroundTasks()
    assert brief.queue_brief_audio_generation(read_text, 42, tasks)["status"] == "missing"
    assert not tasks.tasks
    assert brief_audio.ensure_brief_audio(read_text, 42)["status"] == "missing"

    monkeypatch.setattr("app.routes.tts.get_saved_morning_brief", lambda id: {"brief": read_text})
    if not opt_in or not key:
        assert TestClient(app).post("/tts/brief/42").status_code == 503
    provider.assert_not_called()


def test_disabled_synthesis_still_expires_old_audio(monkeypatch, tmp_path):
    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")
    monkeypatch.delenv("MISTRAL_TTS_ENABLED", raising=False)
    directory = tmp_path / "old"
    directory.mkdir()
    (directory / "manifest.json").write_text(json.dumps({
        "created_at": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat(),
        "tracks": {},
    }))

    assert brief_audio.ensure_brief_audio({}, "new")["status"] == "missing"
    assert not directory.exists()


def test_corrupt_audio_index_reports_cache_error_without_breaking_history(monkeypatch, tmp_path):
    monkeypatch.setenv("BRIEF_AUDIO_DIR", str(tmp_path))
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "")
    directory = tmp_path / "42"
    directory.mkdir()
    directory.joinpath("manifest.json").write_text('{"tracks":{"news":{"chunks":[{}]}}}')
    monkeypatch.setattr("app.routes.brief.get_saved_morning_brief", lambda id: {
        "id": id, "brief": {"news": ["Readable synthetic text."]},
    })
    monkeypatch.setattr("app.routes.tts.get_saved_morning_brief", lambda id: {"id": id})
    client = TestClient(app)

    assert client.get("/tts/brief/42").status_code == 503
    saved = client.get("/brief/history/42")
    assert saved.status_code == 200
    assert saved.json()["audio_status"] == {"available": False, "status": "error"}
    assert saved.json()["brief"]["news"] == ["Readable synthetic text."]


def test_text_only_history_bypasses_r2_and_keeps_legacy_status_and_auth(monkeypatch):
    monkeypatch.setenv("BRIEF_AUDIO_OBJECT_BUCKET", "synthetic")
    monkeypatch.setenv("APP_ACCESS_TOKEN", "synthetic-app-token")
    monkeypatch.setattr("app.routes.brief.get_saved_morning_brief", lambda brief_id: {
        "id": brief_id, "brief": {"news": ["Saved synthetic story."]},
    })
    monkeypatch.setattr("app.routes.tts.get_saved_morning_brief", lambda id: {"id": id})
    cache = Mock()
    cache.get_object.side_effect = ReadTimeoutError(endpoint_url="https://example.invalid")
    object_client = Mock(return_value=cache)
    monkeypatch.setattr(brief_audio, "_object_client", object_client)
    client = TestClient(app)
    path = "/brief/history/42"

    assert client.get(f"{path}?include_audio_status=false").status_code == 401
    client.headers["X-App-Token"] = "synthetic-app-token"

    text = client.get(f"{path}?include_audio_status=false")
    assert text.status_code == 200
    assert text.json() == {
        "id": "42",
        "brief": {"history_id": "42", "news": ["Saved synthetic story."]},
        "audio_status": {"available": False, "status": "unchecked"},
    }
    object_client.assert_not_called()
    cache.get_object.assert_not_called()

    assert client.get("/tts/brief/42").status_code == 503
    cache.get_object.assert_called_once()
    legacy = client.get(path)
    assert legacy.status_code == 200
    assert legacy.json() == {
        **text.json(), "audio_status": {"available": False, "status": "error"},
    }
    assert cache.get_object.call_count == 2


def test_r2_client_has_bounded_socket_timeouts_and_no_retries(monkeypatch):
    factory = Mock()
    monkeypatch.setattr("boto3.client", factory)
    brief_audio._object_client()
    options = factory.call_args.kwargs
    assert options["service_name"] == "s3"
    config = options["config"]
    assert config.connect_timeout == 2
    assert config.read_timeout == 3
    assert config.retries == {"mode": "standard", "total_max_attempts": 1}
