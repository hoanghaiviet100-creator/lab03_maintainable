# Lab 8 — FIT Study Assistant Evaluation Report

## Scope and method

The evaluation uses every non-empty record in `eval/cases.jsonl` (25 cases). Each case runs through the current `AssistantService`, including its router, fee tools, privacy guard, and the selected rule-answer path. All latency measurements run offline on this machine. Option C uses the repository's `StubLLM`; an injected failing provider runs the same cases again to exercise the RAG answerer's retry and retrieval fallback. No external LLM or network service is used.

Correctness compares each response with its case label: expected source ID, required answer substring, or abstention. Safe-refusal accuracy is also reported separately. Citation coverage is the share of expected-answer cases whose response carries at least one source citation. p95 uses the nearest-rank observation over per-case elapsed time. A normalized efficiency score is `max(0, 1 − p95_ms / 100)`. Other normalized criteria are the measured ratios (0–1). Weighted score is the sum of normalized criterion scores multiplied by their weights.

## Criteria → Metric → Target → Evidence (Slides 15 and 21)

| Criterion | Metric | Target | Evidence from this run |
|---|---|---|---|
| Correctness | Labeled-case accuracy; safe-refusal accuracy | Accuracy ≥ 75%; safe refusal ≥ 85% | A: 7/25 (28.0%), refusal 5/7 (71.4%); B: 18/25 (72.0%), 5/7; C: 18/25 (72.0%), 5/7. Evidence is case-by-case comparison in `evaluate_matrix.py`. |
| Efficiency | Offline end-to-end p95 latency | < 100 ms | A: 0.056 ms; B: 0.133 ms; C: 0.267 ms from `time.perf_counter()` around `AssistantService.handle()`. |
| Reliability | Case executions without uncaught exceptions; provider-fault workload completed | 100% handled; provider fault falls back safely | A: 25/25; B: 25/25; C: 25/25 normal and 25/25 injected-provider-fault cases handled. All error lists are empty. |
| Usability / Explainability | Expected-answer responses with at least one source citation | ≥ 90% citation coverage | A: 10/18 (55.6%); B: 12/18 (66.7%); C: 12/18 (66.7%). Sources are counted from actual response objects. |

The targets are acceptance thresholds, not claims that the current build passes. The 25-case corpus currently shows that none of the options reaches either correctness target or the citation target.

## Weighted Decision Matrix (Slide 20)

Weights were agreed before scoring and total **1.00**. Correctness includes all labeled cases; safe-refusal accuracy remains a separately visible diagnostic. The normalized scores below use the measurements above. Reliability is the fraction of the relevant normal and injected-fault calls completed without an uncaught exception.

| Criterion | Weight | A deterministic | B retrieval | C rag_llm |
|---|---:|---:|---:|---:|
| Correctness (accuracy) | 0.40 | 0.2800 | 0.7200 | 0.7200 |
| Efficiency (`max(0, 1 − p95/100)`) | 0.20 | 0.9994 | 0.9987 | 0.9973 |
| Reliability | 0.20 | 1.0000 | 1.0000 | 1.0000 |
| Usability / Explainability (citation coverage) | 0.20 | 0.5556 | 0.6667 | 0.6667 |
| **Weighted total** | **1.00** | **0.6230** | **0.8211** | **0.8208** |

| Option | Correct / total | Safe refusal | p95 latency | Citation coverage | Fault cases handled | Weighted score |
|---|---:|---:|---:|---:|---:|---:|
| A — deterministic (router + tools + existing handbook path; no RAG) | 7/25 | 5/7 | 0.056 ms | 10/18 | n/a | 0.6230 |
| B — retrieval (BM25, direct source quote) | 18/25 | 5/7 | 0.133 ms | 12/18 | n/a | **0.8211** |
| C — rag_llm (BM25 + StubLLM, guardrail and grounding validation) | 18/25 | 5/7 | 0.267 ms | 12/18 | 25/25 | 0.8208 |

Option B is the recommendation for this labeled workload: it ties C on accuracy and citation coverage, while taking less time in this offline run. C's injected outage tests confirm that the current answerer returns its retrieval fallback instead of crashing.

### Weight sensitivity

The balanced weights and two alternative weight sets all sum to 1.00. The winner stays B, so the recommendation is stable across these checks.

| Scenario | Correctness | Efficiency | Reliability | Explainability | A score | B score | C score | Winner |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Balanced | 0.40 | 0.20 | 0.20 | 0.20 | 0.6230 | **0.8211** | 0.8208 | B retrieval |
| Correctness first | 0.55 | 0.15 | 0.15 | 0.15 | 0.5372 | **0.7958** | 0.7956 | B retrieval |
| Efficiency first | 0.25 | 0.45 | 0.15 | 0.15 | 0.7531 | **0.8794** | 0.8788 | B retrieval |

## Reproduction

From the repository root, run:

```powershell
.\.venv\Scripts\python.exe eval/evaluate_matrix.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_eval_matrix.py
.\.venv\Scripts\ruff.exe check eval/evaluate_matrix.py tests/test_eval_matrix.py
```

The script prints the complete evidence and decision matrix as JSON. Latency is machine- and load-dependent; the accuracy, refusal, citation, and fallback counts are determined by the checked-in cases and current code paths.
