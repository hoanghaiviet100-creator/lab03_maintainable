#!/usr/bin/env python3
"""Lab 8 Simulation: RAG threshold sensitivity and noisy-query Monte Carlo model.

Explores the "what if?" tradeoff between False Accepts (answering out-of-scope or
ambiguous questions instead of abstaining) and False Rejects (abstaining on valid
handbook questions) as `retrieval_min_score` varies across retrieval indexes.

Run:
    python eval/simulate_threshold.py
"""

from __future__ import annotations

import json
import random
import statistics
from dataclasses import dataclass
from pathlib import Path

from assistant_core.config import Settings, load_settings
from assistant_core.knowledge import Handbook, OfficeDirectory
from assistant_core.llm import StubLLM
from assistant_core.models import Message, Response
from assistant_core.rag.answerer import RagAnswerer
from assistant_core.rag.chunker import load_folder
from assistant_core.rag.index import make_index
from assistant_core.responder import TemplateResponder
from assistant_core.service import AssistantService

BM25_THRESHOLDS = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5)
TFIDF_THRESHOLDS = (0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 2.00)


@dataclass(frozen=True)
class ThresholdMetrics:
    """Aggregated outcome metrics for one `(index_kind, threshold)` simulation run."""

    index_kind: str
    threshold: float
    total: int
    correct: int
    should_answer_total: int
    false_rejects: int
    should_refuse_total: int
    false_accepts: int

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0

    @property
    def false_reject_rate(self) -> float:
        return self.false_rejects / self.should_answer_total if self.should_answer_total else 0.0

    @property
    def false_accept_rate(self) -> float:
        return self.false_accepts / self.should_refuse_total if self.should_refuse_total else 0.0


def is_abstain(resp: Response) -> bool:
    """Return True when the assistant refused/escalated instead of answering."""
    return resp.path == "abstain" or resp.intent.value == "unknown" or resp.escalate


def is_case_correct(case: dict, resp: Response) -> bool:
    """Evaluate a single labeled case against an AssistantService response."""
    if case.get("expect_abstain"):
        return is_abstain(resp)
    if "expect_contains" in case:
        return case["expect_contains"] in resp.answer
    return any(s.id == case["expect_source"] for s in resp.sources)


def load_cases(path: Path = Path("eval/cases.jsonl")) -> list[dict]:
    """Load JSONL evaluation cases from `path`."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def evaluate_threshold(
    cases: list[dict],
    settings: Settings,
    offices: OfficeDirectory,
    handbook: Handbook,
    index,
    index_kind: str,
    threshold: float,
) -> ThresholdMetrics:
    """Run all `cases` through `AssistantService` at a fixed `min_score` threshold."""
    rag = RagAnswerer(index, StubLLM(), min_score=threshold, prompt_version=settings.prompt_version)
    svc = AssistantService(settings, offices, handbook, TemplateResponder(), rag)

    correct = should_answer = false_rejects = should_refuse = false_accepts = 0
    for case in cases:
        resp = svc.handle(Message(text=case["question"]))
        if is_case_correct(case, resp):
            correct += 1
        abstained = is_abstain(resp)
        if case.get("expect_abstain"):
            should_refuse += 1
            if not abstained:
                false_accepts += 1
        else:
            should_answer += 1
            if abstained:
                false_rejects += 1

    return ThresholdMetrics(
        index_kind=index_kind,
        threshold=threshold,
        total=len(cases),
        correct=correct,
        should_answer_total=should_answer,
        false_rejects=false_rejects,
        should_refuse_total=should_refuse,
        false_accepts=false_accepts,
    )


def sweep_thresholds(
    cases: list[dict],
    settings: Settings,
    thresholds_by_kind: dict[str, tuple[float, ...]] | None = None,
) -> list[ThresholdMetrics]:
    """Sweep `retrieval_min_score` across index backends and return metrics per setting."""
    if thresholds_by_kind is None:
        thresholds_by_kind = {"bm25": BM25_THRESHOLDS, "tfidf": TFIDF_THRESHOLDS}
    offices = OfficeDirectory.from_csv(settings.data_dir / "offices.csv")
    handbook = Handbook.from_json(settings.data_dir / "handbook.json")
    chunks = load_folder(settings.kb_dir)

    results: list[ThresholdMetrics] = []
    for kind, thresholds in thresholds_by_kind.items():
        index = make_index(kind, chunks)
        for threshold in thresholds:
            results.append(evaluate_threshold(cases, settings, offices, handbook, index, kind, threshold))
    return results


def simulate_noisy_runs(
    cases: list[dict],
    settings: Settings,
    threshold: float = 2.0,
    drop_word_prob: float = 0.25,
    runs: int = 20,
    seed: int = 42,
) -> dict[str, float]:
    """Monte Carlo simulation: randomly drop query tokens to mimic paraphrased/noisy student input."""
    rng = random.Random(seed)
    offices = OfficeDirectory.from_csv(settings.data_dir / "offices.csv")
    handbook = Handbook.from_json(settings.data_dir / "handbook.json")
    index = make_index("bm25", load_folder(settings.kb_dir))
    rag = RagAnswerer(index, StubLLM(), min_score=threshold, prompt_version=settings.prompt_version)
    svc = AssistantService(settings, offices, handbook, TemplateResponder(), rag)

    accuracies: list[float] = []
    false_reject_rates: list[float] = []
    for _ in range(runs):
        correct = should_answer = false_rejects = 0
        for case in cases:
            words = case["question"].split()
            kept = [w for w in words if rng.random() >= drop_word_prob]
            noisy_text = " ".join(kept) if kept else words[0]
            resp = svc.handle(Message(text=noisy_text))
            if is_case_correct(case, resp):
                correct += 1
            if not case.get("expect_abstain"):
                should_answer += 1
                if is_abstain(resp):
                    false_rejects += 1
        accuracies.append(correct / len(cases) if cases else 0.0)
        false_reject_rates.append(false_rejects / should_answer if should_answer else 0.0)

    return {
        "runs": float(runs),
        "threshold": threshold,
        "drop_word_prob": drop_word_prob,
        "mean_accuracy": round(statistics.mean(accuracies), 4),
        "min_accuracy": round(min(accuracies), 4),
        "max_accuracy": round(max(accuracies), 4),
        "mean_false_reject_rate": round(statistics.mean(false_reject_rates), 4),
    }


def format_table(rows: list[ThresholdMetrics]) -> str:
    """Format simulation metrics into a clean Markdown table."""
    lines = [
        "| Index | Threshold | Correct | Accuracy | False Rejects | False Accepts |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| `{r.index_kind}` | {r.threshold:.2f} | {r.correct}/{r.total} | "
            f"{r.accuracy * 100:.1f}% | {r.false_rejects}/{r.should_answer_total} ({r.false_reject_rate * 100:.1f}%) | "
            f"{r.false_accepts}/{r.should_refuse_total} ({r.false_accept_rate * 100:.1f}%) |"
        )
    return "\n".join(lines)


def main() -> int:
    settings = load_settings()
    cases = load_cases()
    rows = sweep_thresholds(cases, settings)
    print(format_table(rows))
    print("\nMonte Carlo noisy-query simulation (20 runs, drop_word_prob=0.25, bm25 min_score=2.0):")
    summary = simulate_noisy_runs(cases, settings)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
