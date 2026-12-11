import hmac
import json
import os
import re
from contextlib import closing
from typing import NoReturn

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

import config

router = APIRouter()
OBJECT_KEY = "skillforge/backups/v1/latest.json"
MAX_BYTES = 2 * 1024 * 1024
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
SKILLFORGE_ORIGIN = "https://skillforge.tolu-olusooto.workers.dev"
BACKUP_STORES = {"settings", "sessions", "attempts", "reviewStates", "xpEvents"}
NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


def _fail(status: int, detail: str) -> NoReturn:
    raise HTTPException(status, detail, headers=NO_STORE)


def _authorize(request: Request) -> str:
    if request.headers.get("origin") not in (None, SKILLFORGE_ORIGIN) or request.url.query:
        _fail(403, "This request is outside the SkillForge backup scope.")
    authorization = request.headers.get("authorization", "")
    scheme, _, supplied = authorization.partition(" ")
    if scheme.lower() != "bearer" or not TOKEN_PATTERN.fullmatch(supplied):
        _fail(401, "A SkillForge backup token is required.")
    bucket = os.environ.get("SKILLFORGE_BACKUP_BUCKET", "")
    if not bucket:
        _fail(503, "Cloud backup is unavailable.")
    expected = config.get_secret_value("SKILLFORGE_BACKUP_TOKEN")
    if not TOKEN_PATTERN.fullmatch(expected):
        _fail(503, "Cloud backup is unavailable.")
    if not hmac.compare_digest(supplied, expected):
        _fail(401, "The SkillForge backup token is invalid.")
    return bucket


def _get_backup(bucket: str) -> bytes:
    try:
        result = boto3.client("s3").get_object(
            Bucket=bucket, Key=OBJECT_KEY, Range=f"bytes=0-{MAX_BYTES}",
        )
        with closing(result["Body"]) as stream:
            data = stream.read(MAX_BYTES + 1)
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "NoSuchKey":
            _fail(404, "No SkillForge backup has been saved.")
        _fail(503, "The SkillForge backup could not be retrieved.")
    except BotoCoreError:
        _fail(503, "The SkillForge backup could not be retrieved.")
    if len(data) > MAX_BYTES:
        _fail(502, "The saved SkillForge backup exceeds the size limit.")
    return data


def _save_backup(bucket: str, data: bytes) -> None:
    try:
        boto3.client("s3").put_object(
            Bucket=bucket,
            Key=OBJECT_KEY,
            Body=data,
            ContentType="application/json",
            CacheControl="no-store",
        )
    except (ClientError, BotoCoreError):
        _fail(503, "The SkillForge backup could not be saved.")


def _validate_envelope(data: bytes) -> None:
    try:
        payload = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        _fail(400, "Expected a SkillForge backup JSON file.")
    if not (
        isinstance(payload, dict)
        and payload.keys() == {"format", "version", "exportedAt", "data"}
        and payload["format"] == "skillforge-backup"
        and type(payload["version"]) is int
        and payload["version"] == 1
        and isinstance(payload["exportedAt"], str)
        and isinstance(payload["data"], dict)
        and payload["data"].keys() == BACKUP_STORES
        and all(isinstance(records, list) for records in payload["data"].values())
    ):
        _fail(400, "Expected a version 1 SkillForge backup.")


@router.get("/backup/v1", include_in_schema=False)
async def get_skillforge_backup(request: Request):
    bucket = await run_in_threadpool(_authorize, request)
    data = await run_in_threadpool(_get_backup, bucket)
    return Response(data, media_type="application/json", headers=NO_STORE)


@router.post("/backup/v1", include_in_schema=False, status_code=204)
async def save_skillforge_backup(request: Request):
    bucket = await run_in_threadpool(_authorize, request)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
        _fail(415, "Expected application/json.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            _fail(413, "The SkillForge backup exceeds 2 MiB.")
        data.extend(chunk)
    body = bytes(data)
    _validate_envelope(body)
    await run_in_threadpool(_save_backup, bucket, body)
    return Response(status_code=204, headers=NO_STORE)
