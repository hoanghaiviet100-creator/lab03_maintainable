import json
from pathlib import Path

import httpx
from streamlit.testing.v1 import AppTest

from ui.api_client import AssistantClient, ChatResult
from ui.logic import EXAMPLES, format_answer, format_sources, status_note, validate_input

APP_PATH = str(Path(__file__).resolve().parents[1] / "ui" / "app.py")

OK = {
    "answer": "Room B.201",
    "intent": "office",
    "sources": [{"id": "S26#1", "title": "1 Library borrowing"}],
    "degraded": False,
    "escalate": False,
    "path": "deterministic",
    "request_id": "abc123",
}


def client_with(handler) -> AssistantClient:
    return AssistantClient("http://api.test", transport=httpx.MockTransport(handler))


def test_ask_ok():
    captured = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured["path"] = req.url.path
        captured["body"] = json.loads(req.content)
        return httpx.Response(200, json=OK)

    r = client_with(handler).ask("where is the library", "s1")
    assert captured == {"path": "/v1/chat", "body": {"message": "where is the library", "session_id": "s1"}}
    assert r.ok and r.answer == "Room B.201" and r.intent == "office"
    assert r.sources == OK["sources"] and r.path == "deterministic" and r.request_id == "abc123"


def test_ask_flags_escalate_and_degraded():
    payload = {**OK, "escalate": True, "degraded": True, "path": "abstain"}
    r = client_with(lambda req: httpx.Response(200, json=payload)).ask("unknown", "s1")
    assert r.ok and r.escalate is True and r.degraded is True and r.path == "abstain"


def test_ask_backend_down():
    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    r = client_with(boom).ask("hi", "s1")
    assert not r.ok and "backend" in r.error


def test_ask_timeout():
    def slow(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    r = client_with(slow).ask("hi", "s1")
    assert not r.ok and "taking too long" in r.error


def test_ask_validation_rate_limit_and_server_errors():
    assert "type a question" in client_with(lambda req: httpx.Response(422)).ask("", "s").error
    assert "wait a minute" in client_with(lambda req: httpx.Response(429)).ask("hi", "s").error
    assert "error 500" in client_with(lambda req: httpx.Response(500)).ask("x", "s").error
    assert "invalid response" in client_with(lambda req: httpx.Response(200, text="not-json")).ask("x", "s").error


def test_feedback():
    assert client_with(lambda req: httpx.Response(201, json={})).send_feedback("abc123", 1)
    assert not client_with(lambda req: httpx.Response(404, json={})).send_feedback("missing", -1)

    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    assert not client_with(boom).send_feedback("abc123", 1)


def test_healthy():
    assert client_with(lambda req: httpx.Response(200, json={"status": "ok"})).healthy() is True
    assert client_with(lambda req: httpx.Response(503)).healthy() is False

    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    assert client_with(boom).healthy() is False


def test_validate_input():
    assert validate_input("   ") == "Please type a question."
    assert validate_input("x" * 2001).startswith("Your question is too long")
    assert "English" in validate_input("tôi có thể đăng ký khóa luận không?")
    assert "English" in validate_input("to\u0302i muo\u0302\u0301n ho\u0309i")
    assert validate_input("hello") is None


def test_app_shows_error_when_backend_down(monkeypatch):
    monkeypatch.setattr(AssistantClient, "healthy", lambda self: False)
    at = AppTest.from_file(APP_PATH).run()
    assert at.title[0].value == "🎓 FIT Study Assistant"
    assert len(at.error) == 1
    assert "not reachable" in at.error[0].value


def test_app_healthy_and_session_id_persists(monkeypatch):
    monkeypatch.setattr(AssistantClient, "healthy", lambda self: True)
    at = AppTest.from_file(APP_PATH).run()
    assert len(at.error) == 0
    sid = at.session_state["session_id"]
    assert isinstance(sid, str) and len(sid) == 12
    at.run()
    assert at.session_state["session_id"] == sid


def test_app_thumbs_down_sends_negative_feedback(monkeypatch):
    votes = []

    def send_feedback(self, request_id, rating):
        votes.append((request_id, rating))
        return True

    monkeypatch.setattr(AssistantClient, "healthy", lambda self: True)
    monkeypatch.setattr(AssistantClient, "send_feedback", send_feedback)
    at = AppTest.from_file(APP_PATH)
    at.session_state["messages"] = [
        {"role": "assistant", "content": OK["answer"], "request_id": OK["request_id"]}
    ]
    at.run().button(key="down0").click().run()

    assert not at.exception
    assert votes == [(OK["request_id"], -1)]
    assert OK["request_id"] in at.session_state["rated"]
    assert any("feedback recorded" in c.value for c in at.caption)


def test_app_main_screen_examples_and_ai_notice_visible_without_sidebar(monkeypatch):
    monkeypatch.setattr(AssistantClient, "healthy", lambda self: True)
    at = AppTest.from_file(APP_PATH).run()

    assert any("AI assistant" in c.value for c in at.caption)
    for idx, example in enumerate(EXAMPLES):
        assert at.button(key=f"main_ex_{idx}").label == example


def test_app_thumbs_up_sends_positive_feedback(monkeypatch):
    votes = []

    def send_feedback(self, request_id, rating):
        votes.append((request_id, rating))
        return True

    monkeypatch.setattr(AssistantClient, "healthy", lambda self: True)
    monkeypatch.setattr(AssistantClient, "send_feedback", send_feedback)
    at = AppTest.from_file(APP_PATH)
    at.session_state["messages"] = [{"role": "assistant", "content": OK["answer"], "request_id": OK["request_id"]}]
    at.run().button(key="up0").click().run()

    assert not at.exception
    assert votes == [(OK["request_id"], 1)]
    assert OK["request_id"] in at.session_state["rated"]


def test_app_feedback_failure_keeps_unrated(monkeypatch):
    monkeypatch.setattr(AssistantClient, "healthy", lambda self: True)
    monkeypatch.setattr(AssistantClient, "send_feedback", lambda self, request_id, rating: False)
    at = AppTest.from_file(APP_PATH)
    at.session_state["messages"] = [{"role": "assistant", "content": OK["answer"], "request_id": OK["request_id"]}]
    at.run().button(key="up0").click().run()

    assert not at.exception
    assert OK["request_id"] not in at.session_state["rated"]
    assert len(at.warning) == 1


def test_format_sources():
    assert format_sources([]) == ""
    assert format_sources(OK["sources"]) == "Sources: S26#1 — 1 Library borrowing"


def test_status_note():
    escalated = ChatResult(
        ok=True,
        answer="Please contact the Training Office (room I.101).",
        escalate=True,
    )
    assert "Training Office" in status_note(escalated)
    assert "Training Office" not in format_answer(escalated)
    assert "I.101" not in format_answer(escalated)
    assert format_answer(ChatResult(ok=True, answer="Room B.201")) == "Room B.201"
    assert "source document" in status_note(ChatResult(ok=True, degraded=True))
    assert status_note(ChatResult(ok=True)) is None

