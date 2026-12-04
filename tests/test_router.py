from assistant_core.models import Intent
from assistant_core.router import route

OFFICES = {"library", "training office"}


def test_greeting():
    assert route("Hello!", OFFICES) is Intent.GREETING


def test_fee():
    assert route("tuition for 18 credits", OFFICES) is Intent.FEE


def test_office():
    assert route("where is the library", OFFICES) is Intent.OFFICE


def test_default_rule():
    assert route("can I register my thesis", OFFICES) is Intent.RULE


def test_fee_policy_and_credit_rules_route_to_rule():
    assert route("when is tuition due", OFFICES) is Intent.RULE
    assert route("how much is the regular tuition fee per credit", OFFICES) is Intent.RULE
    assert route("what is the tuition rate per credit for 2026", OFFICES) is Intent.RULE
    assert route("can I register my thesis with 118 credits", OFFICES) is Intent.RULE
    assert route("can I take 32 credits", OFFICES) is Intent.RULE


def test_fee_calculation_without_tuition_keyword():
    assert route("18 credits and 2 retake", OFFICES) is Intent.FEE


def test_library_policy_routes_to_rule_not_office():
    assert route("how long can I keep a library book", OFFICES) is Intent.RULE
    assert route("how many books can I borrow from the library at once", OFFICES) is Intent.RULE
    assert route("can I renew a library book online", OFFICES) is Intent.RULE
    assert route("library", OFFICES) is Intent.OFFICE
