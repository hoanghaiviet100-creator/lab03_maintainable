"""UI logic without Streamlit, so it can be unit-tested."""
from __future__ import annotations

import unicodedata

from ui.api_client import ChatResult

WELCOME = (
    "Hi! I can answer questions about fees, offices and the student handbook "
    "(English only / hiện chỉ hỗ trợ tiếng Anh). "
    "Try: “Can I register my thesis with 118 credits?”"
)
EXAMPLES = [
    "Can I register my thesis with 118 credits?",
    "Tuition for 18 credits and 2 retake",
    "Where is the library?",
    "I lost my student card",
]

_VIETNAMESE_CHARS = frozenset(
    "àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ"
)


def validate_input(text: str) -> str | None:
    """Return an error message for bad input, or None if it is fine."""
    t = text.strip()
    if not t:
        return "Please type a question."
    if len(t) > 2000:
        return "Your question is too long (max 2000 characters)."
    normalized = unicodedata.normalize("NFC", t.lower())
    if any(ch in _VIETNAMESE_CHARS for ch in normalized):
        return (
            "Please ask in English — this assistant only supports English documents "
            "(hiện chỉ hỗ trợ tiếng Anh)."
        )
    return None


def format_sources(sources: list[dict]) -> str:
    """'Sources: H26#5.3 — 5.3 Thesis registration' or '' if none."""
    if not sources:
        return ""
    return "Sources: " + "; ".join(f"{s['id']} — {s['title']}" for s in sources)


def format_answer(result: ChatResult) -> str:
    """Avoid duplicating the Training Office contact notice when `status_note` renders it."""
    if result.escalate:
        return "I could not find a confident answer for this in the official documents."
    return result.answer


def status_note(result: ChatResult) -> str | None:
    if result.escalate:
        return "A staff member can help: Training Office, room I.101 (or ask your academic advisor)."
    if result.degraded:
        return "Shown directly from the source document (the AI helper was unavailable)."
    return None
