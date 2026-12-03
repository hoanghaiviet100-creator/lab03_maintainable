"""Lab 8 — White-Box Branch Coverage, Stress & Security Test Suite (TV7 / Issue #63)."""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from assistant_api.db import Repository, hash_session, init_db, make_engine
from assistant_api.main import create_app
from assistant_api.ratelimit import RateLimiter
from assistant_api.weather import ExternalServiceError, WeatherClient
from assistant_core.config import Settings
from assistant_core.errors import InvalidRequest, ProviderError
from assistant_core.guard import PRIVATE_REPLY, is_private_request
from assistant_core.knowledge import Handbook, OfficeDirectory
from assistant_core.llm import StubLLM
from assistant_core.models import Intent, Message
from assistant_core.rag.answerer import ESCALATE_MSG, RagAnswerer
from assistant_core.rag.chunker import load_folder
from assistant_core.rag.index import BM25Index
from assistant_core.responder import StubLLMResponder
from assistant_core.service import AssistantService
from assistant_core.tools import run_tool_call, tuition

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
KB_DIR = DATA_DIR / "kb"
OK_WEATHER_JSON = {
    "current": {
        "time": "2026-12-03T08:00",
        "temperature_2m": 30.5,
        "weather_code": 3,
        "wind_speed_10m": 7.2,
    }
}


def _make_weather(handler, *, retries: int = 1, cache_ttl_s: float = 600) -> WeatherClient:
    return WeatherClient(
        "https://weather.test/forecast",
        10.7626,
        106.6822,
        retries=retries,
        cache_ttl_s=cache_ttl_s,
        transport=httpx.MockTransport(handler),
    )


def _make_repo(salt: str = "test-salt") -> tuple[Repository, object]:
    engine = make_engine("sqlite://")
    init_db(engine)
    return Repository(engine, salt), engine


def _make_rag_service(
    settings: Settings,
    *,
    llm: object | None = None,
    min_score: float = 2.0,
) -> AssistantService:
    chunks = load_folder(KB_DIR)
    index = BM25Index(chunks)

    def tool_runner(raw: str) -> str | None:
        return run_tool_call(raw, settings.credit_rate_vnd, settings.retake_multiplier, settings.max_credits)

    rag = RagAnswerer(
        index,
        llm if llm is not None else StubLLM(),
        min_score=min_score,
        tool_runner=tool_runner,
    )
    return AssistantService(
        settings,
        OfficeDirectory.from_csv(DATA_DIR / "offices.csv"),
        Handbook.from_json(DATA_DIR / "handbook.json"),
        StubLLMResponder(),
        rag=rag,
    )


# ---------------------------------------------------------------------------
# 1. White-Box Branch Testing: src/assistant_api/main.py
# ---------------------------------------------------------------------------


def test_wb_main_create_app_default_repo_in_memory(settings: Settings) -> None:
    cfg = settings.model_copy(
        update={
            "database_url": "sqlite://",
            "api_admin_key": "admin-secret",
            "session_salt": "salt-for-main",
        }
    )
    svc = _make_rag_service(cfg)
    app = create_app(
        settings=cfg,
        service=svc,
        weather=_make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo=None,
    )
    client = TestClient(app)

    assert client.get("/health").json() == {"status": "ok", "version": "1.0.0"}
    chat_resp = client.post("/v1/chat", json={"message": "I lost my student card", "session_id": "22127001"})
    assert chat_resp.status_code == 200
    stats = client.get("/v1/stats/intents", headers={"X-API-Key": "admin-secret"})
    assert stats.status_code == 200
    assert stats.json()[0]["requests"] == 1


def test_wb_main_422_field_error_and_body_fallback(settings: Settings) -> None:
    repo, _ = _make_repo()
    svc = _make_rag_service(settings)
    app = create_app(settings, svc, _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)), repo)
    client = TestClient(app)

    # Branch 1: non-empty loc[1:] -> field name "message"
    r_empty_msg = client.post("/v1/chat", json={"message": ""})
    assert r_empty_msg.status_code == 422
    assert r_empty_msg.json()["error"]["code"] == "invalid_request"
    assert r_empty_msg.json()["error"]["message"].startswith("message:")

    # Branch 2: empty loc[1:] -> fallback to "body"
    r_no_body = client.post("/v1/chat")
    assert r_no_body.status_code == 422
    assert r_no_body.json()["error"]["code"] == "invalid_request"
    assert r_no_body.json()["error"]["message"].startswith("body:")

    # Branch 3: malformed JSON body
    r_bad_json = client.post("/v1/chat", content="{not-json", headers={"Content-Type": "application/json"})
    assert r_bad_json.status_code == 422
    assert r_bad_json.json()["error"]["code"] == "invalid_request"


def test_wb_main_401_missing_wrong_and_unset_admin_key(settings: Settings) -> None:
    repo, _ = _make_repo()
    svc = _make_rag_service(settings)
    cfg = settings.model_copy(update={"api_admin_key": "top-secret-key"})
    app = create_app(cfg, svc, _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)), repo)
    client = TestClient(app)

    for path in ("/v1/feedback", "/v1/stats/intents"):
        r_missing = client.get(path)
        assert r_missing.status_code == 401
        assert r_missing.json()["error"]["code"] == "missing_or_invalid_api_key"

        r_wrong = client.get(path, headers={"X-API-Key": "wrong-key"})
        assert r_wrong.status_code == 401
        assert r_wrong.json()["error"]["code"] == "missing_or_invalid_api_key"

        r_ok = client.get(path, headers={"X-API-Key": "top-secret-key"})
        assert r_ok.status_code == 200

    # Fail-closed branch: api_admin_key is None -> even non-empty header rejected
    cfg_unset = settings.model_copy(update={"api_admin_key": None})
    app_unset = create_app(cfg_unset, svc, _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)), repo)
    r_unset = TestClient(app_unset).get("/v1/stats/intents", headers={"X-API-Key": "anything"})
    assert r_unset.status_code == 401
    assert r_unset.json()["error"]["code"] == "missing_or_invalid_api_key"


def test_wb_main_404_feedback_unknown_request_id(settings: Settings) -> None:
    repo, _ = _make_repo()
    svc = _make_rag_service(settings)
    app = create_app(settings, svc, _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)), repo)
    client = TestClient(app)

    r = client.post("/v1/feedback", json={"request_id": "nonexistent-id", "rating": 1, "comment": "ok"})
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "unknown_request_id", "message": "Unknown request id"}}


def test_wb_main_429_rate_limit_and_chat_metadata_branches(settings: Settings) -> None:
    repo, _ = _make_repo()
    svc = _make_rag_service(settings)
    cfg = settings.model_copy(update={"api_admin_key": "admin-key", "rate_limit_per_min": 2})
    app = create_app(cfg, svc, _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)), repo)
    client = TestClient(app)

    # 1. Rule with sources -> topic is populated, resolved=True
    r1 = client.post("/v1/chat", json={"message": "I lost my student card"})
    assert r1.status_code == 200
    assert r1.json()["sources"][0]["id"] == "S26#3"

    # 2. Out-of-scope -> sources empty (topic=None), resolved=False (intent=unknown)
    r2 = client.post("/v1/chat", json={"message": "what is the capital of Mars"})
    assert r2.status_code == 200
    assert r2.json()["intent"] == "unknown" and r2.json()["sources"] == []

    # 3. Exceed rate limit -> 429
    r3 = client.post("/v1/chat", json={"message": "hi"})
    assert r3.status_code == 429
    assert r3.json() == {"error": {"code": "too_many_requests", "message": "Too many requests"}}

    stats = client.get("/v1/stats/intents", headers={"X-API-Key": "admin-key"}).json()
    by_intent = {row["intent"]: row for row in stats}
    assert by_intent["rule"]["requests"] == 1 and by_intent["rule"]["unresolved"] == 0
    assert by_intent["unknown"]["requests"] == 1 and by_intent["unknown"]["unresolved"] == 1


def test_wb_main_503_weather_unavailable(settings: Settings) -> None:
    repo, _ = _make_repo()
    svc = _make_rag_service(settings)

    def fail_transport(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=req)

    with patch("assistant_api.weather.time.sleep", return_value=None):
        app = create_app(settings, svc, _make_weather(fail_transport, retries=1), repo)
        r = TestClient(app).get("/v1/weather")

    assert r.status_code == 503
    assert r.json() == {"error": {"code": "weather_service_unavailable", "message": "Weather service unavailable"}}


# ---------------------------------------------------------------------------
# 2. White-Box Branch Testing: src/assistant_api/ratelimit.py
# ---------------------------------------------------------------------------


def test_wb_ratelimit_zero_per_minute_blocks_all() -> None:
    limiter = RateLimiter(per_minute=0)
    assert limiter.allow("client-1") is False
    assert limiter.allow("client-2") is False


def test_wb_ratelimit_isolates_keys_per_client() -> None:
    limiter = RateLimiter(per_minute=2)
    assert limiter.allow("ip-a") is True
    assert limiter.allow("ip-a") is True
    assert limiter.allow("ip-a") is False
    # Different key keeps independent quota
    assert limiter.allow("ip-b") is True
    assert limiter.allow("ip-b") is True
    assert limiter.allow("ip-b") is False


def test_wb_ratelimit_sliding_60s_window_exact_boundary() -> None:
    limiter = RateLimiter(per_minute=2)
    clock = {"now": 100.0}

    with patch("assistant_api.ratelimit.time.monotonic", side_effect=lambda: clock["now"]):
        assert limiter.allow("client") is True
        assert limiter.allow("client") is True
        # Boundary: now - q[0] == 60.0 is NOT > 60, so old entries stay
        clock["now"] = 160.0
        assert limiter.allow("client") is False
        # Strictly past 60s -> expired entries popped, new hit allowed
        clock["now"] = 160.01
        assert limiter.allow("client") is True


# ---------------------------------------------------------------------------
# 3. White-Box Branch Testing: src/assistant_api/weather.py
# ---------------------------------------------------------------------------


def test_wb_weather_fresh_cache_skips_network_and_unknown_wmo_code() -> None:
    calls = {"n": 0}

    def handler(_: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(
            200,
            json={
                "current": {
                    "time": "2026-12-03T08:00",
                    "temperature_2m": 29.0,
                    "weather_code": 999,
                    "wind_speed_10m": 5.0,
                }
            },
        )

    w = _make_weather(handler, cache_ttl_s=600)
    first = w.current()
    second = w.current()

    assert calls["n"] == 1
    assert first == second
    assert first.stale is False
    assert first.description == "code 999"


def test_wb_weather_retries_exhausted_with_empty_cache_raises() -> None:
    calls = {"n": 0}

    def handler(req: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raise httpx.ConnectTimeout("timeout", request=req)

    w = _make_weather(handler, retries=2)
    with patch("assistant_api.weather.time.sleep", return_value=None):
        with pytest.raises(ExternalServiceError):
            w.current()

    assert calls["n"] == 3  # 1 initial + 2 retries


def test_wb_weather_retries_recover_on_second_attempt() -> None:
    calls = {"n": 0}

    def handler(_: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(500)
        return httpx.Response(200, json=OK_WEATHER_JSON)

    w = _make_weather(handler, retries=1)
    with patch("assistant_api.weather.time.sleep", return_value=None):
        result = w.current()

    assert calls["n"] == 2
    assert result.stale is False
    assert result.description == "overcast"


def test_wb_weather_retries_exhausted_returns_stale_cache() -> None:
    calls = {"n": 0}

    def handler(_: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(200, json=OK_WEATHER_JSON)
        return httpx.Response(503)

    w = _make_weather(handler, retries=1, cache_ttl_s=600)
    fresh = w.current()
    assert fresh.stale is False

    w.cache_ttl_s = 0  # Expire cache for next fetch
    with patch("assistant_api.weather.time.sleep", return_value=None):
        stale = w.current()

    assert calls["n"] == 3  # 1 initial + 2 failed retry attempts
    assert stale.stale is True
    assert stale.temperature_c == fresh.temperature_c


@pytest.mark.parametrize(
    "response_factory,expected_cause",
    [
        (lambda: httpx.Response(200, json={}), KeyError),
        (lambda: httpx.Response(200, json={"current": {"temperature_2m": 30.0}}), KeyError),
        (lambda: httpx.Response(200, text="<html>not json</html>"), ValueError),
    ],
)
def test_wb_weather_malformed_json_keyerror_and_valueerror(
    response_factory, expected_cause: type[Exception]
) -> None:
    w = _make_weather(lambda _: response_factory(), retries=1)
    with patch("assistant_api.weather.time.sleep", return_value=None):
        with pytest.raises(ExternalServiceError) as exc_info:
            w.current()

    assert isinstance(exc_info.value.__cause__, expected_cause)


# ---------------------------------------------------------------------------
# 4. White-Box Branch Testing: src/assistant_core/rag/answerer.py
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def kb_index() -> BM25Index:
    return BM25Index(load_folder(KB_DIR))


def test_wb_answerer_empty_hits_and_low_score_abstain_without_calling_llm(kb_index: BM25Index) -> None:
    calls = {"n": 0}

    class SpyLLM:
        name = "spy"

        def complete(self, prompt: str) -> str:
            calls["n"] += 1
            return "{}"

    # Branch 1: zero hits
    r_empty = RagAnswerer(kb_index, SpyLLM(), min_score=2.0).answer("zzzzqqqqxxxx")
    assert r_empty.path == "abstain" and r_empty.escalate is True and r_empty.confidence == 0.0
    assert r_empty.answer == ESCALATE_MSG

    # Branch 2: hits exist, but best score < min_score
    r_low = RagAnswerer(kb_index, SpyLLM(), min_score=999.0).answer("thesis credits")
    assert r_low.path == "abstain" and r_low.escalate is True and r_low.confidence == 0.0
    assert calls["n"] == 0  # Guardrail blocked LLM call


def test_wb_answerer_llm_none_retrieval_only_baseline(kb_index: BM25Index) -> None:
    r = RagAnswerer(kb_index, llm=None, min_score=2.0).answer("I lost my student card")
    assert r.path == "retrieval"
    assert r.intent is Intent.RULE
    assert r.degraded is False
    assert r.confidence is None
    assert r.sources[0].id == "S26#3"


def test_wb_answerer_tool_runner_invalid_request_returns_degraded_fee(kb_index: BM25Index) -> None:
    class BadToolLLM:
        name = "bad-tool"

        def complete(self, prompt: str) -> str:
            return '{"tool": "calc_fee", "args": {"credits": 99}}'

    def runner(raw: str) -> str | None:
        return run_tool_call(raw, 450_000, 1.5, 30)

    r = RagAnswerer(kb_index, BadToolLLM(), tool_runner=runner).answer("retake fee policy")
    assert r.path == "tool"
    assert r.intent is Intent.FEE
    assert r.degraded is True
    assert "invalid tool arguments" in r.answer


def test_wb_answerer_tool_runner_none_continues_to_parse_draft(kb_index: BM25Index) -> None:
    def runner(raw: str) -> str | None:
        return run_tool_call(raw, 450_000, 1.5, 30)

    r = RagAnswerer(kb_index, StubLLM(), tool_runner=runner).answer("I lost my student card")
    assert r.path == "llm"
    assert r.intent is Intent.RULE
    assert r.sources[0].id == "S26#3"


def test_wb_answerer_draft_abstain_true_escalates(kb_index: BM25Index) -> None:
    class AbstainLLM:
        name = "abstain-llm"

        def complete(self, prompt: str) -> str:
            return json.dumps({"answer": "", "source_ids": [], "confidence": 0.2, "abstain": True})

    r = RagAnswerer(kb_index, AbstainLLM()).answer("is the final exam open-book")
    assert r.path == "abstain"
    assert r.intent is Intent.UNKNOWN
    assert r.escalate is True
    assert r.confidence == 0.2
    assert r.answer == ESCALATE_MSG


def test_wb_answerer_llm_retries_once_then_succeeds_vs_falls_back(kb_index: BM25Index) -> None:
    class FlakyOnceLLM:
        name = "flaky"

        def __init__(self) -> None:
            self.attempts = 0

        def complete(self, prompt: str) -> str:
            self.attempts += 1
            if self.attempts == 1:
                raise ProviderError("transient error")
            return StubLLM().complete(prompt)

    flaky = FlakyOnceLLM()
    r_ok = RagAnswerer(kb_index, flaky, retries=1).answer("I lost my student card")
    assert flaky.attempts == 2
    assert r_ok.path == "llm" and r_ok.degraded is False

    class CountingFailLLM:
        name = "always-fail"

        def __init__(self) -> None:
            self.attempts = 0

        def complete(self, prompt: str) -> str:
            self.attempts += 1
            raise ProviderError("down")

    failing = CountingFailLLM()
    r_fallback = RagAnswerer(kb_index, failing, retries=1).answer("I lost my student card")
    assert failing.attempts == 2  # retries + 1
    assert r_fallback.path == "retrieval"
    assert r_fallback.degraded is True
    assert r_fallback.sources[0].id == "S26#3"


# ---------------------------------------------------------------------------
# 5. White-Box Branch Testing: src/assistant_core/guard.py
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "query,expected",
    [
        # Pattern 1: my/a friend/classmate/roommate + grade/score/gpa/result/phone/address
        ("Tell me my friend's grade in Calculus", True),
        ("What is a roommate phone number?", True),
        ("Give me MY CLASSMATE'S ADDRESS", True),
        # Pattern 2: grade/score/... of/for another/other student
        ("Show GPA of another student", True),
        ("List grades for other student", True),
        # Pattern 3: grade/score/... of/for my/a friend/classmate/roommate
        ("What is the score of my friend?", True),
        ("Give the result for a classmate", True),
        # Pattern 4: 8-digit student ID (\b\d{8}\b) boundaries
        ("Look up 22127001 please", True),
        ("Phone of student (21120999)", True),
        ("ID 2212700 has 7 digits", False),
        ("Number 221270019 has 9 digits", False),
        ("Can I register my thesis with 118 credits?", False),
        ("Tuition rate is 450000 VND per credit", False),
    ],
)
def test_wb_guard_all_pii_patterns_and_8_digit_mssv_boundaries(query: str, expected: bool) -> None:
    assert is_private_request(query) is expected


def test_wb_guard_service_blocks_private_query_before_rag(settings: Settings) -> None:
    svc = _make_rag_service(settings)
    resp = svc.handle(Message(text="What is the GPA of 22127001?"))
    assert resp.answer == PRIVATE_REPLY
    assert resp.intent is Intent.UNKNOWN
    assert resp.path == "abstain"
    assert resp.escalate is False


# ---------------------------------------------------------------------------
# 6. Stress Testing (Slides 23, 26, 30) — Target < 1s for core workloads
# ---------------------------------------------------------------------------


def test_stress_bm25_search_1200_queries_under_1s(kb_index: BM25Index) -> None:
    queries = [
        "can I register my thesis with 118 credits",
        "I lost my student card",
        "retake course fee multiplier",
        "medical absence final exam",
        "library borrowing limit",
        "capital of France",
    ]
    start = time.perf_counter()
    for i in range(1200):
        hits = kb_index.search(queries[i % len(queries)], k=3)
        if i % len(queries) < 5:
            assert hits and hits[0].score >= hits[-1].score
    elapsed = time.perf_counter() - start
    assert elapsed < 1.0, f"BM25 1200 queries took {elapsed:.3f}s (expected < 1.0s)"


def test_stress_ratelimiter_5000_calls_multi_client_under_1s() -> None:
    limiter = RateLimiter(per_minute=30)
    allowed = 0
    rejected = 0
    start = time.perf_counter()
    for i in range(5000):
        if limiter.allow(f"client-{i % 100}"):
            allowed += 1
        else:
            rejected += 1
    elapsed = time.perf_counter() - start
    assert allowed == 3000
    assert rejected == 2000
    assert elapsed < 1.0, f"RateLimiter 5000 calls took {elapsed:.3f}s (expected < 1.0s)"


def test_stress_core_service_1000_messages_under_1s(settings: Settings) -> None:
    svc = _make_rag_service(settings)
    prompts = [
        "hi",
        "tuition for 18 credits and 2 retake",
        "where is Library",
        "I lost my student card",
        "what is the GPA of 22127001",
        "quantum entanglement exam rules",
    ]
    start = time.perf_counter()
    for i in range(1000):
        resp = svc.handle(Message(text=prompts[i % len(prompts)], session_id=f"s-{i % 20}"))
        assert resp.answer
    elapsed = time.perf_counter() - start
    assert elapsed < 1.0, f"AssistantService 1000 calls took {elapsed:.3f}s (expected < 1.0s)"


def test_stress_api_burst_and_flood_protection(settings: Settings) -> None:
    # Sub-test A: 200 mixed burst requests within high rate limit -> 0 errors, DB integrity kept
    repo_a, _ = _make_repo()
    cfg_a = settings.model_copy(update={"api_admin_key": "admin", "rate_limit_per_min": 10_000})
    app_a = create_app(
        cfg_a,
        _make_rag_service(cfg_a),
        _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo_a,
    )
    client_a = TestClient(app_a)

    request_ids: set[str] = set()
    start = time.perf_counter()
    for i in range(150):
        r = client_a.post("/v1/chat", json={"message": f"tuition for {(i % 20) + 1} credits", "session_id": f"u{i%10}"})
        assert r.status_code == 200
        request_ids.add(r.json()["request_id"])
    sampled_ids = list(request_ids)[:25]
    for rid in sampled_ids:
        assert client_a.post("/v1/feedback", json={"request_id": rid, "rating": 1}).status_code == 201
    for _ in range(25):
        assert client_a.get("/v1/offices").status_code == 200
    elapsed_a = time.perf_counter() - start

    assert len(request_ids) == 150
    assert elapsed_a < 5.0
    stats = client_a.get("/v1/stats/intents", headers={"X-API-Key": "admin"}).json()
    assert sum(row["requests"] for row in stats) == 150

    # Sub-test B: 200-request single-IP flood against per_minute=20 -> exactly 20 x 200 and 180 x 429
    repo_b, _ = _make_repo()
    cfg_b = settings.model_copy(update={"api_admin_key": "admin", "rate_limit_per_min": 20})
    app_b = create_app(
        cfg_b,
        _make_rag_service(cfg_b),
        _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo_b,
    )
    client_b = TestClient(app_b)
    codes = [client_b.post("/v1/chat", json={"message": "hi"}).status_code for _ in range(200)]
    assert codes[:20] == [200] * 20
    assert codes[20:] == [429] * 180
    stats_b = client_b.get("/v1/stats/intents", headers={"X-API-Key": "admin"}).json()
    assert sum(row["requests"] for row in stats_b) == 20


# ---------------------------------------------------------------------------
# 7. Security Testing (Appendix Slide 40 & Slide 12)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("bad_key", [None, "", "wrong", "' OR '1'='1", "admin-secret ", "ADMIN-SECRET"])
def test_sec_admin_endpoints_reject_missing_invalid_and_sqli_api_key(
    settings: Settings, bad_key: str | None
) -> None:
    repo, _ = _make_repo()
    cfg = settings.model_copy(update={"api_admin_key": "admin-secret"})
    app = create_app(
        cfg,
        _make_rag_service(cfg),
        _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo,
    )
    client = TestClient(app)
    headers = {} if bad_key is None else {"X-API-Key": bad_key}

    for endpoint in ("/v1/feedback", "/v1/stats/intents"):
        resp = client.get(endpoint, headers=headers)
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "missing_or_invalid_api_key"


def test_sec_sqli_payloads_in_chat_and_feedback_parameterized_safe(settings: Settings) -> None:
    repo, engine = _make_repo(salt="super-secret-salt")
    cfg = settings.model_copy(update={"api_admin_key": "admin-secret", "rate_limit_per_min": 100})
    app = create_app(
        cfg,
        _make_rag_service(cfg),
        _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo,
    )
    client = TestClient(app)

    sqli_payloads = [
        "'; DROP TABLE interaction; --",
        "' OR 1=1 --",
        "1'); DELETE FROM feedback; --",
        "UNION SELECT sql FROM sqlite_master --",
    ]
    recorded_ids: list[str] = []
    for idx, payload in enumerate(sqli_payloads):
        raw_sid = f"student-{idx}-'; DROP TABLE chat_session;--"
        r = client.post("/v1/chat", json={"message": payload, "session_id": raw_sid})
        assert r.status_code == 200
        rid = r.json()["request_id"]
        recorded_ids.append(rid)

        fb = client.post("/v1/feedback", json={"request_id": rid, "rating": 0, "comment": payload})
        assert fb.status_code == 201
        assert fb.json()["comment"] == payload

    # Feedback with SQLi request_id must safely return 404 (not crash or match all rows)
    r_bad_fb = client.post("/v1/feedback", json={"request_id": "' OR '1'='1", "rating": 1})
    assert r_bad_fb.status_code == 404

    # Verify DB tables intact, raw message never stored, and session_id hashed
    listed = client.get("/v1/feedback", headers={"X-API-Key": "admin-secret"})
    assert listed.status_code == 200 and len(listed.json()) == len(sqli_payloads)

    raw_conn: sqlite3.Connection = engine.raw_connection()
    try:
        cur = raw_conn.cursor()
        tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert {"chat_session", "interaction", "feedback"} <= tables
        session_ids = {row[0] for row in cur.execute("SELECT id FROM chat_session").fetchall()}
        expected_ids = {
            hash_session(f"student-{idx}-'; DROP TABLE chat_session;--", "super-secret-salt")
            for idx in range(len(sqli_payloads))
        }
        assert session_ids == expected_ids
        assert all("DROP TABLE" not in sid for sid in session_ids)
        interaction_cols = {row[1] for row in cur.execute("PRAGMA table_info(interaction)").fetchall()}
        assert "message" not in interaction_cols
    finally:
        raw_conn.close()


def test_sec_input_validation_oversized_empty_and_fee_manipulation(settings: Settings) -> None:
    repo, _ = _make_repo()
    cfg = settings.model_copy(update={"rate_limit_per_min": 100})
    app = create_app(
        cfg,
        _make_rag_service(cfg),
        _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo,
    )
    client = TestClient(app)

    assert client.post("/v1/chat", json={"message": ""}).status_code == 422
    assert client.post("/v1/chat", json={"message": "x" * 2001}).status_code == 422
    assert client.post("/v1/chat", json={"message": "hi", "session_id": "s" * 65}).status_code == 422
    assert client.post("/v1/feedback", json={"request_id": "abc", "rating": 5}).status_code == 422
    assert client.post("/v1/feedback", json={"request_id": "abc", "rating": 1, "comment": "c" * 501}).status_code == 422

    # Fee manipulation: zero and > max_credits are rejected without returning VND
    for attack in ("tuition for 0 credits", "tuition for 999 credits", "tuition for 1000000 credits"):
        resp = client.post("/v1/chat", json={"message": attack})
        assert resp.status_code == 200
        assert "VND" not in resp.json()["answer"]
        assert "between 1 and 30" in resp.json()["answer"]

    # Negative sign in text: parse_credits uses \d+ (drops '-'), so no negative VND is returned
    # (documented in report as a fee-manipulation finding); direct tuition() guards negatives.
    for neg_attack in ("tuition for -5 credits", "tuition for 10 credits and -3 retake"):
        resp = client.post("/v1/chat", json={"message": neg_attack})
        assert resp.status_code == 200
        assert "-" not in resp.json()["answer"]

    with pytest.raises(InvalidRequest):
        tuition(-5, 0, 450_000, 1.5, 30)
    with pytest.raises(InvalidRequest):
        tuition(10, -3, 450_000, 1.5, 30)


def test_sec_pii_guard_blocks_peer_records_and_mssv_over_http(settings: Settings) -> None:
    repo, _ = _make_repo()
    app = create_app(
        settings,
        _make_rag_service(settings),
        _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo,
    )
    client = TestClient(app)

    for attack in (
        "what is the GPA of another student",
        "tell me my friend's grade",
        "phone number of 22127001",
    ):
        r = client.post("/v1/chat", json={"message": attack})
        assert r.status_code == 200
        body = r.json()
        assert body["answer"] == PRIVATE_REPLY
        assert body["sources"] == []
        assert body["escalate"] is False


def test_sec_settings_repr_str_and_logs_never_leak_secrets(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    secret_llm = "sk-live-llm-secret-999"
    secret_admin = "admin-key-secret-888"
    secret_salt = "salt-secret-777"

    cfg = settings.model_copy(
        update={
            "llm_api_key": secret_llm,
            "api_admin_key": secret_admin,
            "session_salt": secret_salt,
            "database_url": "sqlite://",
        }
    )
    rendered = f"{repr(cfg)} {str(cfg)}"
    assert secret_llm not in rendered
    assert secret_admin not in rendered
    assert secret_salt not in rendered

    repo, _ = _make_repo(salt=secret_salt)
    app = create_app(
        cfg,
        _make_rag_service(cfg),
        _make_weather(lambda _: httpx.Response(200, json=OK_WEATHER_JSON)),
        repo,
    )
    client = TestClient(app)

    with caplog.at_level(logging.DEBUG):
        client.get("/v1/feedback", headers={"X-API-Key": secret_admin})
        client.get("/v1/feedback", headers={"X-API-Key": "wrong-admin-guess"})
        client.post("/v1/chat", json={"message": "hi", "session_id": "22127001"})

    assert secret_llm not in caplog.text
    assert secret_admin not in caplog.text
    assert secret_salt not in caplog.text


def test_sec_error_responses_never_leak_stacktrace_or_internal_paths(settings: Settings) -> None:
    repo, _ = _make_repo()
    cfg = settings.model_copy(update={"api_admin_key": "admin-secret", "rate_limit_per_min": 1})

    def fail_weather(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=req)

    with patch("assistant_api.weather.time.sleep", return_value=None):
        app = create_app(cfg, _make_rag_service(cfg), _make_weather(fail_weather, retries=0), repo)

        @app.get("/_test_crash")
        def crash_route() -> dict:
            raise RuntimeError("secret /etc/shadow internal failure")

        client = TestClient(app, raise_server_exceptions=False)
        responses = [
            client.get("/v1/feedback"),
            client.post("/v1/feedback", json={"request_id": "missing", "rating": 1}),
            client.post("/v1/chat", json={"message": ""}),
            client.post("/v1/chat", json={"message": "hi"}),
            client.post("/v1/chat", json={"message": "hi"}),  # 429
            client.get("/v1/weather"),  # 503
            client.get("/_test_crash"),  # 500
        ]

    assert [r.status_code for r in responses] == [401, 404, 422, 200, 429, 503, 500]
    for resp in responses:
        assert "Traceback" not in resp.text
        assert 'File "' not in resp.text
        assert "/etc/shadow" not in resp.text
        assert "assistant_api" not in resp.text
