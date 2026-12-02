from __future__ import annotations

import pytest

from assistant_core.models import Intent, Response
from eval.simulate_threshold import (
    ThresholdMetrics,
    format_table,
    is_abstain,
    load_cases,
    simulate_noisy_runs,
    sweep_thresholds,
)


def test_threshold_metrics_rates_handle_zero_and_normal():
    empty = ThresholdMetrics("bm25", 2.0, total=0, correct=0, should_answer_total=0, false_rejects=0,
                             should_refuse_total=0, false_accepts=0)
    assert empty.accuracy == 0.0
    assert empty.false_reject_rate == 0.0
    assert empty.false_accept_rate == 0.0

    sample = ThresholdMetrics("bm25", 2.0, total=10, correct=8, should_answer_total=6, false_rejects=1,
                              should_refuse_total=4, false_accepts=1)
    assert sample.accuracy == pytest.approx(0.8)
    assert sample.false_reject_rate == pytest.approx(1 / 6)
    assert sample.false_accept_rate == pytest.approx(0.25)


def test_is_abstain_detects_abstain_unknown_and_escalate():
    assert is_abstain(Response(answer="x", intent=Intent.UNKNOWN, path="abstain", escalate=True))
    assert is_abstain(Response(answer="x", intent=Intent.UNKNOWN, path="deterministic", escalate=False))
    assert not is_abstain(Response(answer="Room B.201", intent=Intent.OFFICE, path="deterministic", escalate=False))


def test_sweep_thresholds_monotone_false_reject_and_accept(settings):
    cases = load_cases()
    rows = sweep_thresholds(cases, settings, thresholds_by_kind={"bm25": (0.5, 2.0, 3.5)})
    assert len(rows) == 3
    low, mid, high = rows
    assert low.false_rejects <= mid.false_rejects <= high.false_rejects
    assert low.false_accepts >= mid.false_accepts >= high.false_accepts
    assert "bm25" in format_table(rows)


def test_tfidf_fails_with_bm25_default_threshold(settings):
    cases = load_cases()
    rows = sweep_thresholds(cases, settings, thresholds_by_kind={"tfidf": (0.15, 2.0)})
    low_t, high_t = rows
    assert low_t.false_rejects < high_t.false_rejects
    assert high_t.false_rejects > 0


def test_simulate_noisy_runs_deterministic_by_seed(settings):
    cases = load_cases()
    run_a = simulate_noisy_runs(cases, settings, runs=5, seed=123)
    run_b = simulate_noisy_runs(cases, settings, runs=5, seed=123)
    assert run_a == run_b
    assert 0.0 <= run_a["min_accuracy"] <= run_a["mean_accuracy"] <= run_a["max_accuracy"] <= 1.0
