from __future__ import annotations

import json

import pytest

from eval.evaluate_matrix import CRITERIA, SENSITIVITY_WEIGHTS, WEIGHTS, evaluate_matrix, load_cases, weighted_score


def test_weights_sum_to_one_for_matrix_and_sensitivity_scenarios():
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)
    assert all(sum(weights.values()) == pytest.approx(1.0) for weights in SENSITIVITY_WEIGHTS.values())


def test_weighted_score_uses_each_weight():
    scores = {"correctness": 1.0, "efficiency": 0.5, "reliability": 0.0, "explainability": 1.0}
    assert weighted_score(scores) == pytest.approx(0.70)
    with pytest.raises(ValueError):
        weighted_score(scores, {**WEIGHTS, "efficiency": 0.3})


def test_load_cases_reads_dynamic_jsonl_count(tmp_path):
    path = tmp_path / "cases.jsonl"
    path.write_text('\n'.join(json.dumps({"id": str(i)}) for i in range(7)), encoding="utf-8")
    assert len(load_cases(path)) == 7


def test_evaluation_report_structure_is_complete():
    # A small fixture keeps this structural unit test independent of the data directory.
    from assistant_core.config import Settings

    result = evaluate_matrix(cases=load_cases()[:2], settings=Settings())
    assert {row["criterion"] for row in result["criteria"]} == {
        "Correctness", "Efficiency", "Reliability", "Usability / Explainability"
    }
    assert len(CRITERIA) == 4
    assert set(result["options"]) == {"A — deterministic", "B — retrieval", "C — rag_llm"}
    assert set(result["decision_matrix"]) == set(result["options"])
    assert set(result["sensitivity"]) == set(SENSITIVITY_WEIGHTS)
    assert result["recommended_option"] in result["options"]
    for option in result["options"].values():
        assert {"accuracy", "p95_latency_ms", "reliability", "citation_coverage"} <= option.keys()
