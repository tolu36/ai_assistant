"""Pass real benchmark WAVs through the current cache and Lambda HTTP entry point."""

import argparse
import base64
from io import BytesIO
import json
from pathlib import Path
from unittest.mock import patch
import wave

from botocore.exceptions import ClientError

from app.aws_lambda import handler
from app.routes import tts as tts_routes
from app.services import brief_audio


MAX_LAMBDA_ENVELOPE = 6 * 1024 * 1024


class ObjectStore:
    def __init__(self):
        self.objects = {}
        self.writes = []

    def put_object(self, Bucket, Key, Body, ContentType):
        self.objects[Bucket, Key] = (Body, ContentType)
        self.writes.append(Key)

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": BytesIO(self.objects[Bucket, Key][0])}


def http(path, token=None):
    headers = {"host": "local.invalid"}
    if token:
        headers["x-app-token"] = token
    return handler({
        "version": "2.0",
        "rawPath": path,
        "rawQueryString": "",
        "headers": headers,
        "requestContext": {
            "stage": "$default",
            "http": {"method": "GET", "path": path, "sourceIp": "127.0.0.1"},
        },
    }, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("wav_dir", type=Path)
    args = parser.parse_args()
    fixture = json.loads(args.fixture.read_text())
    ordered_paths = []
    for section, text in fixture.items():
        for number, _ in enumerate(brief_audio.split_speech_text(text, 1100), 1):
            ordered_paths.append(args.wav_dir / f"{section}-{number:03d}.wav")
    chunks = iter(ordered_paths)

    def synthesis_stub(_):
        return {"response_format": "wav", "media_type": "audio/wav", "audio": next(chunks).read_bytes()}

    store = ObjectStore()
    token = "local-benchmark-token"
    with (
        patch.dict("os.environ", {
            "APP_ACCESS_TOKEN": token, "AWS_EC2_METADATA_DISABLED": "true",
            "BRIEF_AUDIO_OBJECT_BUCKET": "synthetic-only", "MISTRAL_TTS_MAX_CHARS": "1100",
        }),
        patch.object(brief_audio, "_object_client", return_value=store),
        patch.object(brief_audio, "brief_speech_sections", return_value=fixture),
        patch.object(brief_audio, "live_tts_state", return_value="ready"),
        patch.object(brief_audio, "tts_status", return_value={
            "model": "benchmark-piper", "response_format": "wav", "media_type": "audio/wav",
        }),
        patch.object(brief_audio, "generate_mistral_speech", side_effect=synthesis_stub) as synthesis,
        patch.object(tts_routes, "get_saved_morning_brief", return_value={"brief": {}}) as current,
        patch.object(tts_routes, "is_dynamodb_enabled", return_value=False),
    ):
        brief_audio.generate_brief_audio({}, "synthetic")
        assert all(store.objects["synthetic-only", key][1] == "audio/wav" for key in store.writes[:-1])
        assert store.writes[-1].endswith("/manifest.json")
        assert len(store.writes) == len(ordered_paths) + 1
        assert synthesis.call_count == len(ordered_paths)
        assert http("/tts/brief/synthetic")["statusCode"] == 401
        assert http("/tts/brief/synthetic/news/1")["statusCode"] == 401
        manifest = http("/tts/brief/synthetic", token)
        assert manifest["statusCode"] == 200
        tracks = json.loads(manifest["body"])["tracks"]
        max_envelope = 0
        for track in tracks.values():
            for reference in track["chunks"]:
                response = http(reference["url"], token)
                assert response["statusCode"] == 200 and response["isBase64Encoded"]
                assert response["headers"]["content-type"] == "audio/wav"
                assert response["headers"]["cache-control"] == "private, no-store"
                blob = base64.b64decode(response["body"], validate=True)
                assert blob == (args.wav_dir / reference["filename"]).read_bytes()
                with wave.open(BytesIO(blob), "rb") as wav:
                    assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (22050, 1, 2)
                    assert wav.getnframes() > 0
                max_envelope = max(max_envelope, len(json.dumps(response).encode()))
        assert max_envelope < MAX_LAMBDA_ENVELOPE
        current.return_value = None
        assert http("/tts/brief/synthetic", token)["statusCode"] == 404
        assert http("/tts/brief/synthetic/news/1", token)["statusCode"] == 404

    print(json.dumps({
        "chunks": len(ordered_paths), "largest_lambda_envelope_bytes": max_envelope,
        "s3_store": "in-memory R2 contract", "cache": "manifest last, byte exact",
        "request_access": "401 without token, 404 for unavailable brief",
    }))


if __name__ == "__main__":
    main()
