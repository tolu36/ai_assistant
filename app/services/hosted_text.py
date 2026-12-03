"""Opt-in hosted chat completions. Each brief/task owns its budget and breakers."""
import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import os
import re
import time
from urllib.parse import urlsplit

import httpx

import config


MODELS = {"cloudflare": "@cf/openai/gpt-oss-20b", "groq": "openai/gpt-oss-20b"}
MAX_PROMPT_BYTES = 8192
MAX_ATTEMPTS = 6
MAX_RESERVED_TOKENS = 20000
RUN_SECONDS = 20
REQUEST_SECONDS = 6
# Leave time for the first request in each brief section and one failed attempt.
BRIEF_REQUEST_SECONDS = 5
_OBSERVATIONS = {}


def _omit_provider_request_log(record):
    # HTTPX's INFO request line contains the Cloudflare account identifier.
    return not (isinstance(record.args, tuple) and any(
        isinstance(arg, httpx.URL) and arg.host in {"api.cloudflare.com", "api.groq.com"}
        for arg in record.args
    ))


logging.getLogger("httpx").addFilter(_omit_provider_request_log)


@dataclass
class TextRun:
    deadline: float | None = field(default_factory=lambda: time.monotonic() + RUN_SECONDS)
    inference_elapsed: float = 0.0
    attempts: int = 0
    reserved: int = 0
    reported_tokens: int = 0
    disabled: set = field(default_factory=set)

    def remaining_seconds(self, now):
        if self.deadline is None:
            return RUN_SECONDS - self.inference_elapsed
        return self.deadline - now

    def can_attempt(self, size, output, remaining):
        return (0 < size <= MAX_PROMPT_BYTES and output >= 1 and remaining > 0
                and self.attempts < MAX_ATTEMPTS
                and self.reserved + size + 128 + output <= MAX_RESERVED_TOKENS)


_CURRENT = ContextVar("text_run", default=None)


@contextmanager
def text_run(*, inference_only=False):
    current = _CURRENT.get()
    if current is not None:
        yield current
        return
    run = TextRun(deadline=None) if inference_only else TextRun()
    token = _CURRENT.set(run)
    try:
        yield run
    finally:
        _CURRENT.reset(token)


def model_name(provider):
    return os.getenv(f"{provider.upper()}_TEXT_MODEL") or MODELS[provider]


def _settings(provider):
    if provider == "cloudflare":
        account = os.getenv("CLOUDFLARE_ACCOUNT_ID") or config.CLOUDFLARE_ACCOUNT_ID
        url = os.getenv("CLOUDFLARE_TEXT_URL") or (
            f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
        )
        host = "api.cloudflare.com"
        path = r"/client/v4/accounts/[0-9a-fA-F]{32}/ai/v1/chat/completions"
        key = os.getenv("CLOUDFLARE_AI_TOKEN") or config.CLOUDFLARE_AI_TOKEN
    else:
        url = os.getenv("GROQ_TEXT_URL") or "https://api.groq.com/openai/v1/chat/completions"
        host = "api.groq.com"
        path = r"/openai/v1/chat/completions"
        key = os.getenv("GROQ_API_KEY") or config.GROQ_API_KEY
    try:
        parts = urlsplit(url)
    except ValueError:
        return url, "", model_name(provider)
    valid = (parts.scheme == "https" and parts.netloc == host and
             re.fullmatch(path, parts.path) and not parts.query and not parts.fragment)
    return url, key if valid else "", model_name(provider)


def status(provider):
    url, key, model = _settings(provider)
    identity = (url, model, hash(key))
    observation = _OBSERVATIONS.get(provider)
    last = observation[1] if observation and observation[0] == identity else {}
    return {"provider": provider, "model_name": model, "device": "api", "loaded": False,
            "configured": bool(key), "reachable": last.get("reachable"),
            "verified": last.get("verified", False), "observed_at": last.get("at"),
            "last_error": last.get("error")}


async def _post(url, key, payload, timeout):
    async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
        async with client.stream("POST", url, headers={"Authorization": f"Bearer {key}"},
                                 json=payload) as response:
            response.raise_for_status()
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body.extend(chunk)
                if len(body) > 65536:
                    raise ValueError("oversize response")
            return json.loads(body)


def can_generate(provider, min_prompt_bytes, max_tokens):
    run = _CURRENT.get() or TextRun()
    _, key, _ = _settings(provider)
    return (bool(key) and provider not in run.disabled
            and run.can_attempt(min_prompt_bytes, min(512, max_tokens),
                                run.remaining_seconds(time.monotonic())))


def generate(provider, prompt, max_tokens):
    run = _CURRENT.get()
    url, key, model = _settings(provider)
    if not key or provider in run.disabled:
        raise RuntimeError("Provider unavailable for this run")
    size = len(prompt.encode("utf-8"))
    output = min(512, max_tokens)
    reserve = size + 128 + output  # UTF-8 byte upper estimate plus chat framing.
    started = time.monotonic()
    remaining = run.remaining_seconds(started)
    if not run.can_attempt(size, output, remaining):
        raise RuntimeError("Text budget exhausted")
    run.attempts += 1
    run.reserved += reserve
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
               "stream": False, "reasoning_effort": "low"}
    payload["max_tokens" if provider == "cloudflare" else "max_completion_tokens"] = output
    request_limit = BRIEF_REQUEST_SECONDS if run.deadline is None else REQUEST_SECONDS
    timeout = min(request_limit, remaining)
    error = None
    reachable = False
    try:
        # Sync FastAPI routes and scheduled Lambda actions; leave Mangum's loop intact.
        loop = asyncio.new_event_loop()
        try:
            data = loop.run_until_complete(asyncio.wait_for(_post(url, key, payload, timeout), timeout))
        finally:
            loop.close()
        reachable = True
        choice = data["choices"][0]
        usage = data.get("usage", {}).get("total_tokens")
        if type(usage) is int and usage >= 0:
            run.reported_tokens += usage
            run.reserved += max(0, usage - reserve)
        message = choice["message"]
        content = message["content"]
        if (choice.get("finish_reason") != "stop" or message.get("role") != "assistant"
                or message.get("tool_calls") or message.get("refusal") or not isinstance(content, str)
                or not content.strip() or time.monotonic() >= started + timeout):
            raise ValueError("incomplete response")
    except httpx.HTTPStatusError as exc:
        reachable = True
        error = f"http_{exc.response.status_code}"
    except (httpx.TimeoutException, TimeoutError):
        error = "timeout"
    except httpx.RequestError:
        error = "transport"
    except (ValueError, TypeError, IndexError, KeyError, AttributeError):
        reachable = True
        error = "invalid_response"
    finally:
        run.inference_elapsed += time.monotonic() - started
    _OBSERVATIONS[provider] = ((url, model, hash(key)), {
        "at": datetime.now(timezone.utc).isoformat(), "reachable": reachable,
        "verified": error is None, "error": error,
    })
    if error:
        run.disabled.add(provider)
        raise RuntimeError(error)
    return content.strip()
