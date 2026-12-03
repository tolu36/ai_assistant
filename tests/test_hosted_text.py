import asyncio
from datetime import date
import json
import logging
from types import SimpleNamespace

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


@pytest.fixture
def brief_feeds(monkeypatch):
    for name in ("DAILY_NOTE_PROVIDER", "NEWS_SUMMARY_PROVIDER", "FINANCE_INTELLIGENCE_PROVIDER"):
        monkeypatch.setenv(name, "llm")
    public_feed = "https://example.invalid/market-rss"
    ticker_feed = "https://finance.yahoo.com/rss/headline?s=PRIVATE-PREF"
    monkeypatch.setenv("FINANCE_RSS_FEEDS", f"{public_feed},{ticker_feed}")
    monkeypatch.setenv("FINANCE_TICKER_FEED_LIMIT", "1")
    monkeypatch.setattr(brief, "load_preferences", lambda: {"sports_teams": [], "sports_interests": [],
                        "finance_watchlist": ["PRIVATE-PREF"], "finance_topics": ["Private theme"]})
    monkeypatch.setattr(brief, "build_sports_section", lambda: [])
    monkeypatch.setattr(brief, "NEWS_SUMMARY_MAX_ARTICLES", 6)
    monkeypatch.setattr(brief, "fetch_rss_headlines", lambda feeds: [
        {"title": f"Story {i}", "summary": f"RSS {i}.", "link": str(i)} for i in range(6)
    ])

    def fetch_feed(url, limit):
        if url == public_feed:
            return [{"title": "Rates held steady.", "summary": "The generic RSS description.",
                     "link": "https://example.invalid/rates"}], ""
        assert url == ticker_feed
        return [{"title": "A new acquisition was announced.", "summary": "PRIVATE-PREF in the release.",
                 "link": "https://example.invalid/acquisition"}], ""

    monkeypatch.setattr(brief, "_fetch_single_rss_feed", fetch_feed)
    articles = []

    def fetch_article(link):
        articles.append(link)
        return "The library opens Monday. The park opens Tuesday."

    monkeypatch.setattr(brief, "fetch_article_text", fetch_article)
    return articles


def prompt_for(request):
    return json.loads(request.content)["messages"][0]["content"]


def valid_brief_completion(request):
    if "daily note" in prompt_for(request):
        return completion('{"quote":"Keep learning every day.","reflection":"What went well today?"}')
    return completion('{"indices":[0]}')


@pytest.mark.parametrize("fail_finance_primary", [False, True])
def test_six_headline_brief_shares_budget_and_keeps_finance_private(
    transport, brief_feeds, fail_finance_primary
):
    def respond(request):
        if (fail_finance_primary and request.url.host == "api.cloudflare.com"
                and "Rates held steady." in prompt_for(request)):
            return httpx.Response(402)
        return valid_brief_completion(request)

    calls = transport(respond)
    result = brief.generate_morning_brief(date(2026, 1, 1))
    enriched = 3 if fail_finance_primary else 4
    provider = "groq" if fail_finance_primary else "cloudflare"
    assert list(result)[:5] == ["date", "daily_quote", "news", "sports", "finance"]
    assert result["text_usage"] == {"requests": 6, "reported_tokens": 12 * (enriched + 2)}
    assert result["daily_quote"][0]["generated_by"] == "cloudflare"
    assert [item["summary"] for item in result["news"]] == [
        "The library opens Monday." if i < enriched else f"RSS {i}." for i in range(6)
    ]
    assert [item["summary_provider"] for item in result["news"]] == (
        [provider] * enriched + ["rss"] * (6 - enriched)
    )
    assert result["finance"][0]["summary"] == "Rates held steady."
    assert result["finance"][0]["generated_by"] == provider
    assert any(item.get("matched_ticker") == "PRIVATE-PREF"
               and item["title"] == "A new acquisition was announced." for item in result["finance"])
    assert brief_feeds == [str(i) for i in range(enriched)]
    finance_calls = [req for req in calls if "Rates held steady." in prompt_for(req)]
    assert [req.url.host for req in finance_calls] == (
        ["api.cloudflare.com", "api.groq.com"] if fail_finance_primary else ["api.cloudflare.com"]
    )
    for request in calls:
        for private in ("PRIVATE-PREF", "Private theme", "A new acquisition",
                        "The generic RSS description", "example.invalid"):
            assert private not in prompt_for(request)


def test_finance_without_public_headlines_uses_local_fallback(transport, brief_feeds, monkeypatch):
    calls = transport(lambda request: pytest.fail("No public source excerpts"))
    monkeypatch.setenv("FINANCE_RSS_FEEDS", "https://finance.yahoo.com/rss/headline?s=PRIVATE-PREF")
    cards = brief.build_finance_section()
    assert cards[0]["generated_by"] == "fallback"
    assert any(item.get("matched_ticker") == "PRIVATE-PREF" for item in cards)
    assert not calls


def test_finance_legacy_remote_provider_also_uses_public_titles(brief_feeds, monkeypatch):
    prompts = []

    def generate(prompt):
        prompts.append(prompt)
        return "Rates held steady."

    monkeypatch.setenv("MODEL_PROVIDER", "mistral")
    monkeypatch.setattr(brief, "generate_llm_text", generate)
    assert brief.build_finance_section()[0]["summary"] == "Rates held steady."
    assert len(prompts) == 1
    assert "Rates held steady." in prompts[0]
    for private in ("PRIVATE-PREF", "Private theme", "A new acquisition", "The generic RSS description"):
        assert private not in prompts[0]


def test_slow_feeds_leave_time_for_all_three_features(transport, brief_feeds, monkeypatch):
    now = 0
    fetch_finance = brief.fetch_rss_items
    fetch_news = brief.fetch_rss_headlines
    fetch_article = brief.fetch_article_text
    monkeypatch.setattr(hosted, "time", SimpleNamespace(monotonic=lambda: now))

    def delayed(fetch):
        def retrieve(*args, **kwargs):
            nonlocal now
            now += 25
            return fetch(*args, **kwargs)
        return retrieve

    def respond(request):
        nonlocal now
        now += 4
        if request.url.host == "api.cloudflare.com":
            return httpx.Response(503)
        return valid_brief_completion(request)

    calls = transport(respond)
    monkeypatch.setattr(brief, "fetch_rss_items", delayed(fetch_finance))
    monkeypatch.setattr(brief, "fetch_rss_headlines", delayed(fetch_news))
    monkeypatch.setattr(brief, "fetch_article_text", delayed(fetch_article))
    result = brief.generate_morning_brief(date(2026, 1, 1))
    assert result["daily_quote"][0]["generated_by"] == "groq"
    assert result["finance"][0]["generated_by"] == "groq"
    assert [item["summary_provider"] for item in result["news"]] == ["groq"] + ["rss"] * 5
    assert brief_feeds == ["0", "1"]
    assert len(calls) == result["text_usage"]["requests"] == 5


@pytest.mark.parametrize("unavailable", ["tokens", "time", "circuits", "credentials"])
def test_news_skips_article_fetch_without_inference_capacity(
    transport, brief_feeds, monkeypatch, unavailable
):
    calls = transport(lambda request: pytest.fail("Unexpected inference attempt"))
    with hosted.text_run(inference_only=True) as run:
        if unavailable == "tokens":
            run.reserved = hosted.MAX_RESERVED_TOKENS - 400
        elif unavailable == "time":
            run.inference_elapsed = hosted.RUN_SECONDS
        elif unavailable == "circuits":
            run.disabled.update(hosted.MODELS)
        else:
            monkeypatch.setenv("CLOUDFLARE_TEXT_URL", "https://example.invalid/cloudflare")
            monkeypatch.setenv("GROQ_TEXT_URL", "https://example.invalid/groq")
        result = brief.build_news_section()
    assert [item["summary"] for item in result] == [f"RSS {i}." for i in range(6)]
    assert all(item["summary_provider"] == "rss" for item in result)
    assert not brief_feeds and not calls


def test_invalid_structured_outputs_use_deterministic_features(transport, monkeypatch):
    transport(lambda req: completion('{"quote":null,"reflection":[],"indices":[99]}'))
    monkeypatch.setenv("DAILY_NOTE_PROVIDER", "llm")
    monkeypatch.setenv("NEWS_SUMMARY_PROVIDER", "llm")
    monkeypatch.setenv("FINANCE_INTELLIGENCE_PROVIDER", "llm")
    assert brief.build_daily_quote_section(date(2026, 1, 1))[0]["generated_by"] == "fallback"
    story = {"summary": "Original RSS."}
    assert brief.summarize_article(story, "Original article.") == "Original RSS."
    assert story["summary_provider"] == "rss"
    headlines = [{"title": "Rates stable"}]
    cards = brief._finance_intelligence_cards(headlines, [], [], public_headlines=headlines)
    assert cards[0]["generated_by"] == "fallback"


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
