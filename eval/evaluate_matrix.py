#!/usr/bin/env python3
"""Measure assistant design options and rank them with a weighted decision matrix."""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from assistant_core.config import Settings, load_settings  # noqa: E402
from assistant_core.errors import ProviderError  # noqa: E402
from assistant_core.knowledge import Handbook, OfficeDirectory  # noqa: E402
from assistant_core.llm import StubLLM  # noqa: E402
from assistant_core.models import Message, Response  # noqa: E402
from assistant_core.rag.answerer import RagAnswerer  # noqa: E402
from assistant_core.rag.chunker import load_folder  # noqa: E402
from assistant_core.rag.index import make_index  # noqa: E402
from assistant_core.responder import TemplateResponder  # noqa: E402
from assistant_core.service import AssistantService  # noqa: E402
from assistant_core.tools import run_tool_call  # noqa: E402

WEIGHTS = {"correctness": 0.40, "efficiency": 0.20, "reliability": 0.20, "explainability": 0.20}
SENSITIVITY_WEIGHTS = {
    "balanced": WEIGHTS,
    "correctness_first": {"correctness": 0.55, "efficiency": 0.15, "reliability": 0.15, "explainability": 0.15},
    "efficiency_first": {"correctness": 0.25, "efficiency": 0.45, "reliability": 0.15, "explainability": 0.15},
}
CRITERIA = [
    {
        "criterion": "Correctness", "metric": "Labeled-case accuracy; safe-refusal accuracy",
        "target": "Accuracy ≥ 75%; safe refusal ≥ 85%", "evidence_key": "accuracy; abstain_accuracy",
    },
    {
        "criterion": "Efficiency", "metric": "Offline end-to-end p95 latency", "target": "< 100 ms",
        "evidence_key": "p95_latency_ms",
    },
    {
        "criterion": "Reliability",
        "metric": "Cases completed without an uncaught exception, including provider faults",
        "target": "100% handled; provider fault degrades safely", "evidence_key": "reliability",
    },
    {
        "criterion": "Usability / Explainability",
        "metric": "Answered policy responses with at least one source citation",
        "target": "≥ 90% citation coverage", "evidence_key": "citation_coverage",
    },
]


def load_cases(path: Path | str = ROOT / "eval" / "cases.jsonl") -> list[dict[str, Any]]:
    """Read all non-empty JSONL case records from the provided path."""
    file_path = Path(path)
    if not file_path.is_absolute():
        file_path = ROOT / file_path
    return [json.loads(line) for line in file_path.read_text(encoding="utf-8").splitlines() if line.strip()]


def weighted_score(scores: dict[str, float], weights: dict[str, float] = WEIGHTS) -> float:
    """Return a 0–1 weighted score after validating matching criteria and normalized weights."""
    if set(scores) != set(weights):
        raise ValueError("scores and weights must contain the same criteria")
    if any(value < 0 for value in weights.values()) or not math.isclose(sum(weights.values()), 1.0):
        raise ValueError("weights must be non-negative and sum to 1.0")
    if any(not 0 <= value <= 1 for value in scores.values()):
        raise ValueError("criterion scores must be between 0 and 1")
    return sum(scores[key] * weights[key] for key in weights)


def _correct(case: dict[str, Any], response: Response) -> bool:
    if case.get("expect_abstain"):
        return response.path == "abstain" or response.intent.value == "unknown" or response.escalate
    if "expect_contains" in case:
        return case["expect_contains"] in response.answer
    return any(source.id == case["expect_source"] for source in response.sources)


class _FailingLLM:
    """Provider fault fixture used to measure the answerer's safe fallback behavior."""

    name = "failing-provider"

    def complete(self, prompt: str) -> str:
        raise ProviderError("simulated provider outage")


def _make_services(settings: Settings) -> dict[str, AssistantService]:
    offices = OfficeDirectory.from_csv(settings.data_dir / "offices.csv")
    handbook = Handbook.from_json(settings.data_dir / "handbook.json")
    chunks = load_folder(settings.kb_dir)
    index = make_index(settings.retrieval_kind, chunks)

    def tool_runner(raw: str) -> str | None:
        return run_tool_call(raw, settings.credit_rate_vnd, settings.retake_multiplier, settings.max_credits)

    deterministic = AssistantService(settings, offices, handbook, TemplateResponder())
    retrieval = AssistantService(
        settings, offices, handbook, TemplateResponder(),
        RagAnswerer(index, None, settings.retrieval_min_score, prompt_version=settings.prompt_version,
                    tool_runner=tool_runner),
    )
    rag_llm = AssistantService(
        settings, offices, handbook, TemplateResponder(),
        RagAnswerer(index, StubLLM(), settings.retrieval_min_score, prompt_version=settings.prompt_version,
                    tool_runner=tool_runner),
    )
    return {"A — deterministic": deterministic, "B — retrieval": retrieval, "C — rag_llm": rag_llm}


def _score_option(cases: list[dict[str, Any]], service: AssistantService, settings: Settings) -> dict[str, Any]:
    latencies: list[float] = []
    correct = cited = answered = handled = abstain_correct = abstain_total = 0
    errors: list[str] = []
    for case in cases:
        started = time.perf_counter()
        try:
            response = service.handle(Message(text=case["question"]))
            handled += 1
            correct += _correct(case, response)
            if case.get("expect_abstain"):
                abstain_total += 1
                abstain_correct += (
                    response.path == "abstain" or response.intent.value == "unknown" or response.escalate
                )
            else:
                answered += 1
                cited += bool(response.sources)
        except Exception as exc:  # noqa: BLE001 — measuring uncaught application-path failures
            errors.append(f"{case.get('id', '?')}: {type(exc).__name__}: {exc}")
        latencies.append((time.perf_counter() - started) * 1000)

    # Repeat the labeled workload with an injected provider outage for C. This tests the
    # real RagAnswerer fallback path without depending on network access or a paid provider.
    fault_cases = 0
    fault_service = None
    if service.rag is not None and service.rag.llm is not None:
        office = service.offices
        handbook = service.handbook
        failed_rag = RagAnswerer(
            service.rag.index, _FailingLLM(), settings.retrieval_min_score,
            prompt_version=settings.prompt_version, tool_runner=service.rag.tool_runner,
        )
        fault_service = AssistantService(settings, office, handbook, TemplateResponder(), failed_rag)
    if fault_service is not None:
        for case in cases:
            try:
                fault_service.handle(Message(text=case["question"]))
                fault_cases += 1
            except Exception as exc:  # noqa: BLE001 — measuring provider-fault recovery failures
                errors.append(f"provider-fault {case.get('id', '?')}: {type(exc).__name__}: {exc}")

    p95 = _percentile95(latencies)
    total = len(cases)
    accuracy = correct / total if total else 0.0
    reliability = (handled + fault_cases) / (total * (2 if fault_service else 1)) if total else 1.0
    citation_coverage = cited / answered if answered else 1.0
    normalized = {
        "correctness": accuracy,
        "efficiency": max(0.0, 1.0 - p95 / 100.0),
        "reliability": reliability,
        "explainability": citation_coverage,
    }
    return {
        "total_cases": total, "correct": correct, "accuracy": accuracy,
        "abstain_accuracy": abstain_correct / abstain_total if abstain_total else 1.0,
        "p95_latency_ms": round(p95, 3), "answered_cases": answered,
        "cited_answers": cited, "citation_coverage": citation_coverage,
        "handled_cases": handled, "provider_fault_cases_handled": fault_cases,
        "reliability": reliability, "errors": errors, "normalized_scores": normalized,
    }


def _percentile95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def evaluate_matrix(cases: list[dict[str, Any]] | None = None, settings: Settings | None = None) -> dict[str, Any]:
    """Run all three options and return criterion evidence, matrix scores, and sensitivity results."""
    cases = load_cases() if cases is None else cases
    settings = settings or load_settings(env_file=str(ROOT / ".env"))
    settings = settings.model_copy(update={
        "data_dir": settings.data_dir if settings.data_dir.is_absolute() else ROOT / settings.data_dir,
        "kb_dir": settings.kb_dir if settings.kb_dir.is_absolute() else ROOT / settings.kb_dir,
    })
    options = {name: _score_option(cases, service, settings) for name, service in _make_services(settings).items()}
    scores = {name: result["normalized_scores"] for name, result in options.items()}
    decision = {
        name: {"criterion_scores": scores[name], "weighted_score": weighted_score(scores[name])}
        for name in options
    }
    sensitivity = {}
    for label, weights in SENSITIVITY_WEIGHTS.items():
        totals = {name: weighted_score(scores[name], weights) for name in options}
        sensitivity[label] = {"weights": dict(weights), "scores": totals, "winner": max(totals, key=totals.get)}
    return {
        "criteria": [dict(row) for row in CRITERIA],
        "weights": dict(WEIGHTS),
        "options": options,
        "decision_matrix": decision,
        "sensitivity": sensitivity,
        "recommended_option": max(decision, key=lambda name: decision[name]["weighted_score"]),
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = evaluate_matrix()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
