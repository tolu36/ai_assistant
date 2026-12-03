import asyncio
from datetime import date
import json
import logging

import httpx
import pytest

from app.services import brief_generator as brief
from app.services import hosted_text as hosted
from app.services import llm_parser as llm


def completion(content, usage=12):
    return httpx.Response(200, json={
        "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
        "usage": {"total_tokens": usage},
    })


@pytest.fixture
def transport(monkeypatch):
    for key, value in {
        "MODEL_PROVIDER": "cloudflare", "MODEL_FALLBACK_PROVIDER": "groq",
        "CLOUDFLARE_ACCOUNT_ID": "a" * 32, "CLOUDFLARE_AI_TOKEN": "synthetic-cf",
        "GROQ_API_KEY": "synthetic-groq", "MODEL_MAX_TOKENS": "256",
        "HOSTED_TASK_TEXT": "false",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(hosted, "_OBSERVATIONS", {})
    client = httpx.AsyncClient
    calls = []

    def install(handler):
        def dispatch(request):
            calls.append(request)
            return handler(request)
        mock = httpx.MockTransport(dispatch)
        monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=mock, **kw))
        return calls
    return install


@pytest.mark.parametrize("failure", [401, 402, 403, 429, 500, 503, "timeout", "transport",
                                      "bad_json", "empty", "truncated", "wrong_shape"])
def test_fallback_and_breaker_across_features_reset_next_run(transport, failure, caplog):
    def respond(request):
        if request.url.host == "api.groq.com":
            return completion("secondary")
        if isinstance(failure, int):
            return httpx.Response(failure, text="secret response body")
        if failure == "timeout":
            raise httpx.ReadTimeout("secret URL")
        if failure == "transport":
            raise httpx.ConnectError("secret URL")
        if failure == "bad_json":
            return httpx.Response(200, content=b"{")
        if failure == "empty":
            return completion(" ")
        if failure == "truncated":
            return httpx.Response(200, json={"choices": [{"finish_reason": "length",
                                                          "message": {"content": "partial"}}]})
        return httpx.Response(200, json=[])
    calls = transport(respond)
    caplog.set_level(logging.INFO)
    with hosted.text_run() as run:
        for _ in range(2):
            assert llm.generate_with_provider("private prompt") == ("secondary", "groq")
        assert run.attempts == 3
        assert run.reported_tokens == (36 if failure == "empty" else 24)
    assert llm.generate_llm_text("private prompt") == "secondary"
    assert [r.url.host for r in calls] == ["api.cloudflare.com", "api.groq.com", "api.groq.com",
                                          "api.cloudflare.com", "api.groq.com"]
    cf, groq = llm.get_llm_status()["providers"]
    assert cf["configured"] and not cf["verified"]
    assert cf["reachable"] == (failure not in ("timeout", "transport"))
    assert groq["verified"] and groq["reachable"]
    for secret in ("private prompt", "secret URL", "secret response body", "synthetic-cf", "a" * 32):
        assert secret not in caplog.text and secret not in str(cf)


def test_offline_status_activation_and_request_shapes(transport, monkeypatch):
    calls = transport(lambda req: completion("answer"))
    for check in (False, True):
        state = llm.get_llm_status(check)["providers"][0]
        assert state["configured"] and state["reachable"] is None and not state["verified"]
    monkeypatch.setenv("MODEL_PROVIDER", "fallback")
    with pytest.raises(RuntimeError):
        llm.generate_llm_text("hello")
    assert not calls
    for provider, host, path, key, model, cap in [
        ("cloudflare", "api.cloudflare.com", "/client/v4/accounts/" + "a"*32 + "/ai/v1/chat/completions",
         "synthetic-cf", "@cf/openai/gpt-oss-20b", "max_tokens"),
        ("groq", "api.groq.com", "/openai/v1/chat/completions", "synthetic-groq",
         "openai/gpt-oss-20b", "max_completion_tokens"),
    ]:
        monkeypatch.setenv("MODEL_PROVIDER", provider)
        assert llm.generate_llm_text("hello") == "answer"
        req = calls[-1]
        assert req.url.host == host and req.url.path == path
        assert req.headers["Authorization"] == "Bearer " + key
        assert json.loads(req.content) == {"model": model, "messages": [{"role": "user", "content": "hello"}],
                                          "stream": False, "reasoning_effort": "low", cap: 256}
    monkeypatch.setenv("GROQ_API_KEY", "rotated")
    assert not llm.get_llm_status()["providers"][0]["verified"]


def test_missing_key_untrusted_url_and_no_paid_escalation(transport, monkeypatch):
    calls = transport(lambda req: pytest.fail("unexpected request"))
    monkeypatch.setenv("MODEL_FALLBACK_PROVIDER", "mistral")
    monkeypatch.setenv("CLOUDFLARE_TEXT_URL", "https://example.invalid/capture")
    assert llm.get_llm_status()["provider_chain"] == ["cloudflare", "deterministic"]
    assert not llm.get_llm_status()["enabled"]
    with pytest.raises(RuntimeError):
        llm.generate_llm_text("test")
    monkeypatch.delenv("CLOUDFLARE_TEXT_URL")
    monkeypatch.delenv("CLOUDFLARE_AI_TOKEN")
    monkeypatch.setattr(hosted.config, "CLOUDFLARE_AI_TOKEN", "")
    with pytest.raises(RuntimeError):
        llm.generate_llm_text("test")
    assert not calls


def test_budgets_include_failed_attempts_and_do_not_dispatch_oversize(transport, monkeypatch):
    calls = transport(lambda req: completion("ok"))
    monkeypatch.setenv("MODEL_MAX_TOKENS", "9000")
    with hosted.text_run() as run:
        with pytest.raises(RuntimeError):
            llm.generate_llm_text("é" * 4097)
        for _ in range(2):
            assert llm.generate_llm_text("x" * 8000) == "ok"
        with pytest.raises(RuntimeError):
            llm.generate_llm_text("x" * 8000)
        assert run.attempts == len(calls) == 2
        assert json.loads(calls[0].content)["max_tokens"] == 512
    with hosted.text_run():
        for _ in range(hosted.MAX_ATTEMPTS):
            llm.generate_llm_text("short")
        with pytest.raises(RuntimeError):
            llm.generate_llm_text("short")
    assert len(calls) == 2 + hosted.MAX_ATTEMPTS


def test_deadline_cancels_inflight_call_and_skips_secondary(transport, monkeypatch):
    transport(lambda req: pytest.fail("unexpected request"))
    started, cancelled = [], []
    async def slow(*args):
        started.append(True)
        try:
            await asyncio.sleep(30)
        finally:
            cancelled.append(True)
    monkeypatch.setattr(hosted, "_post", slow)
    with hosted.text_run() as run:
        run.deadline = hosted.time.monotonic() + .05
        with pytest.raises(RuntimeError):
            llm.generate_llm_text("slow")
        assert started == cancelled == [True]
        assert run.attempts == 1


def test_brief_uses_one_budget_and_renders_only_selected_sources(transport, monkeypatch):
    def respond(request):
        if request.url.host == "api.cloudflare.com":
            return httpx.Response(402)
        prompt = json.loads(request.content)["messages"][0]["content"]
        assert "PRIVATE-PREF" not in prompt
        if "daily note" in prompt:
            return completion(json.dumps({"quote": "Keep learning every day.", "reflection": "What went well today?"}))
        return completion('{"indices":[0]}')
    calls = transport(respond)
    for name in ("DAILY_NOTE_PROVIDER", "NEWS_SUMMARY_PROVIDER", "FINANCE_INTELLIGENCE_PROVIDER"):
        monkeypatch.setenv(name, "llm")
    monkeypatch.setattr(brief, "fetch_rss_headlines", lambda feeds: [{"title": "Fixture", "summary": "RSS."}])
    monkeypatch.setattr(brief, "fetch_article_text", lambda link: "The library opens Monday. The park opens Tuesday.")
    monkeypatch.setattr(brief, "load_preferences", lambda: {"sports_teams": [], "sports_interests": [],
                        "finance_watchlist": ["PRIVATE-PREF"], "finance_topics": ["PRIVATE-PREF"]})
    monkeypatch.setattr(brief, "fetch_rss_items", lambda *a, **kw: [{"title": "Rates held steady.",
                        "source": "Fixture", "summary": "No change.", "link": "https://example.invalid"}])
    result = brief.generate_morning_brief(date(2026, 1, 1))
    assert result["text_usage"] == {"requests": 4, "reported_tokens": 36}
    assert result["daily_quote"][0]["generated_by"] == "groq"
    assert result["news"][0]["summary"] == "The library opens Monday."
    assert result["news"][0]["summary_provider"] == "groq"
    assert result["finance"][0]["summary"] == "Rates held steady."
    assert result["finance"][0]["generated_by"] == "groq"
    assert len(calls) == 4


def test_invalid_structured_outputs_use_deterministic_features(transport, monkeypatch):
    transport(lambda req: completion('{"quote":null,"reflection":[],"indices":[99]}'))
    monkeypatch.setenv("DAILY_NOTE_PROVIDER", "llm")
    monkeypatch.setenv("NEWS_SUMMARY_PROVIDER", "llm")
    monkeypatch.setenv("FINANCE_INTELLIGENCE_PROVIDER", "llm")
    assert brief.build_daily_quote_section(date(2026, 1, 1))[0]["generated_by"] == "fallback"
    story = {"summary": "Original RSS."}
    assert brief.summarize_article(story, "Original article.") == "Original RSS."
    assert story["summary_provider"] == "rss"
    assert brief._finance_intelligence_cards([{"title": "Rates stable"}], [], [])[0]["generated_by"] == "fallback"


def test_task_privacy_and_validated_secondary(transport, monkeypatch):
    def respond(request):
        if request.url.host == "api.cloudflare.com":
            return completion('{"title":"Study","duration_minutes":-5}')
        return completion('{"title":"Study","duration_minutes":30,"frequency_days_per_week":null}')
    calls = transport(respond)
    assert llm.parse_task("Study for 30 minutes")["parser_provider"] == "fallback"
    assert not calls
    monkeypatch.setenv("HOSTED_TASK_TEXT", "true")
    task = llm.parse_task("Study for 30 minutes")
    assert task["parser_provider"] == "groq" and task["duration_minutes"] == 30
    assert task["text_usage"]["requests"] == len(calls) == 2
