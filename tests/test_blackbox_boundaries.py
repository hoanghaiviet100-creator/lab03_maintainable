"""Lab 8 black-box cases; each parameter ID maps to the test plan."""

import pytest
from pydantic import ValidationError

from assistant_api.schemas import ChatRequest, FeedbackIn
from assistant_core.errors import InvalidRequest
from assistant_core.llm import StubLLM
from assistant_core.models import Intent
from assistant_core.rag.answerer import RagAnswerer
from assistant_core.rag.chunker import Chunk
from assistant_core.rag.index import Hit
from assistant_core.tools import FeeArgs, tuition
from ui.logic import validate_input


def assert_validation_error(exc: ValidationError, field: str, code: str) -> None:
    assert [(error["loc"], error["type"]) for error in exc.errors()] == [((field,), code)]


@pytest.mark.parametrize(
    ("credits", "retake", "expected_total", "tuition_error", "schema_error"),
    [
        pytest.param(0, 0, None, "Credits must be between", ("credits", "greater_than_equal"), id="FEE-01"),
        pytest.param(1, 0, 450_000, None, None, id="FEE-02"),
        pytest.param(18, 0, 8_100_000, None, None, id="FEE-03"),
        pytest.param(30, 0, 13_500_000, None, None, id="FEE-04"),
        pytest.param(31, 0, None, "Credits must be between", ("credits", "less_than_equal"), id="FEE-05"),
        pytest.param(1, -1, None, "Retake credits cannot be negative", ("retake", "greater_than_equal"), id="FEE-06"),
        pytest.param(1, 30, 20_700_000, None, None, id="FEE-07"),
        pytest.param(1, 31, 21_375_000, None, ("retake", "less_than_equal"), id="FEE-08"),
        pytest.param(18, 2, 9_450_000, None, None, id="FEE-09"),
    ],
)
def test_fee_boundaries(credits, retake, expected_total, tuition_error, schema_error):
    if tuition_error is None:
        assert tuition(credits, retake, 450_000, 1.5, 30) == expected_total
    else:
        with pytest.raises(InvalidRequest, match=tuition_error):
            tuition(credits, retake, 450_000, 1.5, 30)

    if schema_error is None:
        args = FeeArgs(credits=credits, retake=retake)
        assert (args.credits, args.retake) == (credits, retake)
    else:
        with pytest.raises(ValidationError) as exc:
            FeeArgs(credits=credits, retake=retake)
        assert_validation_error(exc.value, *schema_error)


@pytest.mark.parametrize(
    ("question", "ui_error_prefix", "schema_error"),
    [
        pytest.param("", "Please type a question.", "string_too_short", id="CHAT-01"),
        pytest.param("x", None, None, id="CHAT-02"),
        pytest.param("x" * 2000, None, None, id="CHAT-03"),
        pytest.param("x" * 2001, "Your question is too long", "string_too_long", id="CHAT-04"),
        pytest.param(" \t\n ", "Please type a question.", None, id="CHAT-05"),
        pytest.param("Tôi muốn hỏi học phí.", "Please ask in English", None, id="CHAT-06"),
        pytest.param("To\u0302i muo\u0302\u0301n ho\u0309i", "Please ask in English", None, id="CHAT-07"),
        pytest.param(" " + "x" * 2000, None, "string_too_long", id="CHAT-08"),
    ],
)
def test_question_boundaries(question, ui_error_prefix, schema_error):
    ui_result = validate_input(question)
    if ui_error_prefix is None:
        assert ui_result is None
    else:
        assert isinstance(ui_result, str)
        assert ui_result.startswith(ui_error_prefix)

    if schema_error is None:
        assert ChatRequest(message=question).message == question
    else:
        with pytest.raises(ValidationError) as exc:
            ChatRequest(message=question)
        assert_validation_error(exc.value, "message", schema_error)


@pytest.mark.parametrize(
    ("rating", "error"),
    [
        pytest.param(-2, "greater_than_equal", id="FB-01"),
        pytest.param(-1, None, id="FB-02"),
        pytest.param(0, None, id="FB-03"),
        pytest.param(1, None, id="FB-04"),
        pytest.param(2, "less_than_equal", id="FB-05"),
    ],
)
def test_feedback_rating_boundaries(rating, error):
    if error is None:
        assert FeedbackIn(request_id="req-1", rating=rating).rating == rating
    else:
        with pytest.raises(ValidationError) as exc:
            FeedbackIn(request_id="req-1", rating=rating)
        assert_validation_error(exc.value, "rating", error)


@pytest.mark.parametrize(
    ("length", "accepted"),
    [
        pytest.param(500, True, id="FB-06"),
        pytest.param(501, False, id="FB-07"),
    ],
)
def test_feedback_comment_boundaries(length, accepted):
    comment = "a" * length
    if accepted:
        assert FeedbackIn(request_id="req-1", rating=0, comment=comment).comment == comment
    else:
        with pytest.raises(ValidationError) as exc:
            FeedbackIn(request_id="req-1", rating=0, comment=comment)
        assert_validation_error(exc.value, "comment", "string_too_long")


class FixedScoreIndex:
    """Supply one known score through the public search interface."""

    chunk = Chunk(
        id="TEST#1",
        doc_id="TEST",
        title="1 Registration",
        text="Registration opens on Monday.",
        version="1",
        owner="Lab 8",
    )

    def __init__(self, score: float):
        self.score = score

    def search(self, query: str, k: int = 3) -> list[Hit]:
        return [Hit(chunk=self.chunk, score=self.score)]


class CountingLLM(StubLLM):
    """Use deterministic output and make provider calls observable."""

    def __init__(self):
        super().__init__()
        self.calls = 0

    def complete(self, prompt: str) -> str:
        self.calls += 1
        return super().complete(prompt)


@pytest.mark.parametrize(
    ("score", "expected_path"),
    [
        pytest.param(1.999, "abstain", id="RAG-01"),
        pytest.param(2.0, "llm", id="RAG-02"),
        pytest.param(2.001, "llm", id="RAG-03"),
    ],
)
def test_rag_score_boundary(score, expected_path):
    llm = CountingLLM()
    response = RagAnswerer(FixedScoreIndex(score), llm, min_score=2.0).answer("When does registration open?")

    assert response.path == expected_path
    assert not response.degraded
    if expected_path == "abstain":
        assert llm.calls == 0
        assert response.intent == Intent.UNKNOWN
        assert response.escalate and response.confidence == 0.0
        assert not response.sources
    else:
        assert llm.calls == 1
        assert response.intent == Intent.RULE
        assert not response.escalate
        assert "Registration opens on Monday." in response.answer
        assert [source.id for source in response.sources] == ["TEST#1"]
