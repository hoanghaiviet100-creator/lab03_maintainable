"""Decide which capability handles a message. Rules first — no AI needed."""

from __future__ import annotations

import re

from assistant_core.models import Intent
from assistant_core.tools import normalize_credit_words

GREETINGS = frozenset({"hi", "hello", "hey", "xin chao"})
FEE_WORDS = ("fee", "tuition")
FEE_POLICY_WORDS = ("due", "deadline", "rate", "per credit", "refund", "policy", "multiplier", "when is")
OFFICE_LOOKUP_WORDS = ("where", "room", "location", "floor", "building", "open", "opening", "hour", "hours", "contact")
SERVICE_POLICY_WORDS = (
    "book",
    "books",
    "borrow",
    "borrowing",
    "renew",
    "keep",
    "loan",
    "reserve",
    "password",
    "card",
    "replace",
    "reset",
    "refund",
    "limit",
    "many",
    "long",
    "rule",
)
CREDIT_NUMBER_RE = re.compile(r"-?\d+\s*credits?\b")
RETAKE_RE = re.compile(r"-?\d+\s*retakes?\b")
FEE_FOR_NUMBER_RE = re.compile(r"\b(?:fee|tuition)\s+(?:for|of)\s+-?\d+\b")


def _is_fee_calculation(text: str) -> bool:
    normalized = normalize_credit_words(text)
    has_fee_word = any(re.search(rf"\b{w}\b", normalized) for w in FEE_WORDS)
    has_credit_count = bool(CREDIT_NUMBER_RE.search(normalized))
    has_retake = bool(RETAKE_RE.search(normalized))
    if has_fee_word:
        if any(w in normalized for w in FEE_POLICY_WORDS) and not (has_credit_count or has_retake):
            return False
        return has_credit_count or has_retake or bool(FEE_FOR_NUMBER_RE.search(normalized))
    return has_credit_count and has_retake and not any(w in normalized for w in FEE_POLICY_WORDS)


def _is_office_lookup(text: str, office_names: set[str]) -> bool:
    matched_name = next((name for name in office_names if re.search(rf"\b{re.escape(name)}\b", text)), None)
    if matched_name is None:
        return False
    if any(re.search(rf"\b{w}\b", text) for w in SERVICE_POLICY_WORDS):
        return False
    if text == matched_name:
        return True
    return any(re.search(rf"\b{w}\b", text) for w in OFFICE_LOOKUP_WORDS)


def route(text: str, office_names: set[str]) -> Intent:
    t = text.lower().strip().rstrip("?!.")
    if t in GREETINGS:
        return Intent.GREETING
    if _is_fee_calculation(t):
        return Intent.FEE
    if _is_office_lookup(t, office_names):
        return Intent.OFFICE
    return Intent.RULE
