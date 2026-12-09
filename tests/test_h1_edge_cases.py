"""Lab 8 H1: prove (or fix) an AI-assisted function with at least 5 edge-case tests."""

import pytest

from assistant_core.errors import InvalidRequest
from assistant_core.tools import parse_credits, tuition


def test_h1_parse_credits_empty_input():
    with pytest.raises(InvalidRequest):
        parse_credits("")
    with pytest.raises(InvalidRequest):
        parse_credits("   \t\n  ")


def test_h1_parse_credits_zero_values():
    assert parse_credits("tuition for 18 credits and zero retakes") == (18, 0)
    credits, retake = parse_credits("tuition for 0 credits")
    assert (credits, retake) == (0, 0)
    with pytest.raises(InvalidRequest):
        tuition(credits, retake, 450_000, 1.5, 30)


def test_h1_parse_credits_very_large_values():
    credits, retake = parse_credits("tuition for 999999999999 credits")
    assert (credits, retake) == (999_999_999_999, 0)
    with pytest.raises(InvalidRequest):
        tuition(credits, retake, 450_000, 1.5, 30)


def test_h1_parse_credits_vietnamese_text():
    assert parse_credits("học phí 18 tín chỉ") == (18, 0)
    with pytest.raises(InvalidRequest):
        parse_credits("học phí mười tám tín chỉ")


@pytest.mark.parametrize("bad_input", [None, 18, ["18 credits"], {"credits": 18}])
def test_h1_parse_credits_wrong_types(bad_input):
    with pytest.raises(InvalidRequest):
        parse_credits(bad_input)


def test_h1_parse_credits_word_numbers():
    assert parse_credits("tuition for five credits and two retakes") == (5, 2)
