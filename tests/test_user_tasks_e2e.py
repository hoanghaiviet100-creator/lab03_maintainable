"""End-to-end tests simulating the 3 Lab 8 user-testing tasks across Streamlit UI and FastAPI backend."""
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from assistant_api.db import Repository, init_db, make_engine
from assistant_api.main import create_app
from assistant_api.weather import WeatherClient
from assistant_core import build_service
from assistant_core.config import Settings
from ui.api_client import AssistantClient

APP_PATH = str(Path(__file__).resolve().parents[1] / "ui" / "app.py")
DATA_DIR = Path(__file__).resolve().parents[1] / "data"


class _TestClientTransport(httpx.BaseTransport):
    """Bridge httpx.Client requests directly to FastAPI TestClient in-process."""

    def __init__(self, test_client: TestClient) -> None:
        self._tc = test_client

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        resp = self._tc.request(
            method=request.method,
            url=str(request.url.raw_path, "ascii"),
            headers=dict(request.headers),
            content=request.content,
        )
        return httpx.Response(
            status_code=resp.status_code,
            headers=resp.headers,
            content=resp.content,
            request=request,
        )


@pytest.fixture
def e2e_app(monkeypatch):
    """Build a full FastAPI + AssistantService app and point UI AssistantClient at it."""
    settings = Settings(data_dir=DATA_DIR, llm_provider="stub", api_admin_key="test-admin", rate_limit_per_min=60)
    service = build_service(settings)
    engine = make_engine("sqlite://")
    init_db(engine)
    repo = Repository(engine, "e2e-salt")
    weather = WeatherClient(
        "https://weather.test/forecast",
        settings.campus_lat,
        settings.campus_lon,
        transport=httpx.MockTransport(lambda req: httpx.Response(503)),
    )
    app = create_app(settings=settings, service=service, weather=weather, repo=repo)
    test_client = TestClient(app)
    transport = _TestClientTransport(test_client)

    orig_init = AssistantClient.__init__

    def patched_init(
        self: AssistantClient,
        base_url: str = "http://127.0.0.1:8000",
        timeout_s: float = 20.0,
        transport_override: httpx.BaseTransport | None = None,
    ) -> None:
        orig_init(self, base_url="http://testserver", timeout_s=timeout_s, transport=transport_override or transport)

    monkeypatch.setattr(AssistantClient, "__init__", patched_init)
    return test_client


def _all_text(at: AppTest) -> list[str]:
    return [el.value for el in [*at.markdown, *at.caption, *at.info, *at.warning, *at.error]]


def test_task_1_thesis_credits_and_source_citation(e2e_app):
    """Task 1: Ask about thesis registration with 118 credits and verify H26#5.3 source."""
    at = AppTest.from_file(APP_PATH).run()
    assert not at.exception
    assert not at.error

    at.chat_input[0].set_value("Can I register my thesis with 118 credits?").run()

    assert not at.exception
    assert not at.warning
    assert any("120" in m.value for m in at.markdown)
    assert any("H26#5.3" in c.value and "5.3 Thesis registration" in c.value for c in at.caption)
    assert len(at.info) == 0


def test_task_2_tuition_calculation_and_library_hours(e2e_app):
    """Task 2: Calculate tuition for 18 credits + 2 retake and check library opening hours."""
    at = AppTest.from_file(APP_PATH).run()

    at.chat_input[0].set_value("Tuition for 18 credits and 2 retake").run()
    assert not at.exception
    assert any("9,450,000 VND" in m.value for m in at.markdown)

    at.chat_input[0].set_value("Where is the library?").run()
    assert not at.exception
    texts = "\n".join(_all_text(at))
    assert "B.201" in texts
    assert "07:00-20:00" in texts


def test_task_3_out_of_scope_escalation_validation_and_feedback(e2e_app):
    """Task 3: Verify Vietnamese input warning, out-of-scope escalation, and thumbs-down feedback."""
    at = AppTest.from_file(APP_PATH).run()

    # Sub-step 3a: Vietnamese input triggers polite UI warning without crashing or calling backend
    at.chat_input[0].set_value("tôi có thể đăng ký khóa luận với 118 tín chỉ không?").run()
    assert not at.exception
    assert any("English" in w.value for w in at.warning)

    # Sub-step 3b: Out-of-scope English question triggers escalation note (Training Office, I.101)
    at.chat_input[0].set_value("What is the capital of France?").run()
    assert not at.exception
    assert any("Training Office" in info.value and "I.101" in info.value for info in at.info)

    # Sub-step 3c: User clicks thumbs-down on the escalated answer -> stored via /v1/feedback
    msg_idx, msg = next(
        (i, m) for i, m in enumerate(at.session_state["messages"]) if m.get("request_id")
    )
    rid = msg["request_id"]

    at.button(key=f"down{msg_idx}").click().run()
    assert not at.exception
    assert rid in at.session_state["rated"]

    fb_resp = e2e_app.get("/v1/feedback", headers={"X-API-Key": "test-admin"})
    assert fb_resp.status_code == 200
    rows = fb_resp.json()
    assert len(rows) == 1 and rows[0]["request_id"] == rid and rows[0]["rating"] == -1

