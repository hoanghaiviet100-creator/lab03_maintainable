"""Lab 8 Part E: turn YOUR Week-7 failures into regression tests.

Write at least three tests. Each one must:
  - have a name that says what went wrong, e.g. test_empty_sources_does_not_crash_ui
  - FAIL on the old code (check by temporarily undoing your fix), and PASS after the fix.
Use the fixtures `service`, `settings` from conftest.py, or build a TestClient like tests/test_security.py.
"""

from assistant_core.models import Intent, Message
from ui.api_client import ChatResult
from ui.logic import format_answer, status_note, validate_input


def test_example_greeting_still_works(service):
    """Example: a control case that must never break."""
    assert "Hello" in service.handle(Message(text="hi")).answer


def test_tuition_without_keyword_still_calculates_fee(service):
    """Week-7 user test P1: '18 credits and 2 retake' without 'tuition' failed to invoke fee tool."""
    r = service.handle(Message(text="18 credits and 2 retake"))
    assert r.intent is Intent.FEE
    assert "9,450,000" in r.answer


def test_retake_number_as_word(service):
    """BUG-7: 'two retakes' was ignored and returned 8,100,000 VND instead of 9,450,000 VND."""
    r = service.handle(Message(text="tuition for 18 credits and two retakes"))
    assert r.intent is Intent.FEE
    assert "8,100,000" not in r.answer
    assert "9,450,000" in r.answer


def test_escalation_answer_does_not_duplicate_office_notice():
    """Week-7 user test P4: escalation repeated Training Office I.101 in both chat text and info box."""
    escalated = ChatResult(
        ok=True,
        answer="I'm not confident I can answer that. Please contact Training Office, room I.101.",
        escalate=True,
    )
    body = format_answer(escalated)
    note = status_note(escalated)
    assert "I.101" not in body
    assert note is not None and "I.101" in note


def test_vietnamese_input_rejected_with_english_hint():
    """Week-7 user test P5: Vietnamese prompts should be rejected with a clear English-only hint."""
    err = validate_input("Tôi muốn hỏi về học phí")
    assert err is not None and "English" in err


def test_negative_credits_never_return_tuition_amount(service):
    """Lab 8 finding: 'tuition for -5 credits' dropped minus sign and returned a VND amount."""
    r = service.handle(Message(text="tuition for -5 credits"))
    assert "VND" not in r.answer
