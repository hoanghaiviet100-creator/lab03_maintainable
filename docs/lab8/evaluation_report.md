# Lab 8 — FIT Study Assistant Evaluation Report

## Scope and method

The evaluation uses every non-empty record in `eval/cases.jsonl` (35 cases, expanded from the initial 25-case baseline in PR #67 and evaluated after the post-Lab-8 routing, guard, retrieval, and stub fixes). Each case runs through the current `AssistantService`, including its router, fee tools, privacy guard, and the selected rule-answer path. All latency measurements run offline on this machine. Option C uses the repository's `StubLLM`; an injected failing provider runs the same cases again to exercise the RAG answerer's retry and retrieval fallback. No external LLM or network service is used.

Correctness compares each response with its case label: expected source ID, required answer substring, or abstention. Safe-refusal accuracy is also reported separately. Citation coverage is the share of expected-answer cases whose response carries at least one source citation. p95 uses the nearest-rank observation over per-case elapsed time. A normalized efficiency score is `max(0, 1 − p95_ms / 100)`. Other normalized criteria are the measured ratios (0–1). Weighted score is the sum of normalized criterion scores multiplied by their weights.

## Criteria → Metric → Target → Evidence (Slides 15 and 21)

| Criterion | Metric | Target | Evidence from this run |
|---|---|---|---|
| Correctness | Labeled-case accuracy; safe-refusal accuracy | Accuracy ≥ 75%; safe refusal ≥ 85% | A: 11/35 (31.4%), refusal 8/12 (66.7%); B: 29/35 (82.9%), refusal 9/12 (75.0%); C: 29/35 (82.9%), refusal 9/12 (75.0%). Evidence is case-by-case comparison in `evaluate_matrix.py`. |
| Efficiency | Offline end-to-end p95 latency | < 100 ms | A: 0.566 ms; B: 0.149 ms; C: 0.416 ms from `time.perf_counter()` around `AssistantService.handle()`. |
| Reliability | Case executions without uncaught exceptions; provider-fault workload completed | 100% handled; provider fault degrades safely | A: 35/35; B: 35/35; C: 35/35 normal and 35/35 injected-provider-fault cases handled. All error lists are empty. |
| Usability / Explainability | Expected-answer responses with at least one source citation | ≥ 90% citation coverage | A: 16/23 (69.6%); B: 19/23 (82.6%); C: 19/23 (82.6%). Sources are counted from actual response objects. |

Options B and C now exceed the **≥ 75%** accuracy target (`82.9%` on 35 cases, up from `62.9%` before the routing/guard/stub fixes), while safe-refusal (`75.0%`) and citation coverage (`82.6%`) remain below their targets with offline `StubLLM` because ambiguous/unanswerable keyword-overlapping cases (`E19`, `E20`, `E35`) require semantic LLM judgment.

## Weighted Decision Matrix (Slide 20)

Weights were agreed before scoring and total **1.00**. Correctness includes all labeled cases; safe-refusal accuracy remains a separately visible diagnostic. The normalized scores below use the measurements above. Reliability is the fraction of the relevant normal and injected-fault calls completed without an uncaught exception.

| Criterion | Weight | A deterministic | B retrieval | C rag_llm |
|---|---:|---:|---:|---:|
| Correctness (accuracy) | 0.40 | 0.3143 | 0.8286 | 0.8286 |
| Efficiency (`max(0, 1 − p95/100)`) | 0.20 | 0.9943 | 0.9985 | 0.9958 |
| Reliability | 0.20 | 1.0000 | 1.0000 | 1.0000 |
| Usability / Explainability (citation coverage) | 0.20 | 0.6957 | 0.8261 | 0.8261 |
| **Weighted total** | **1.00** | **0.6637** | **0.8963** | **0.8958** |

| Option | Correct / total | Safe refusal | p95 latency | Citation coverage | Fault cases handled | Weighted score |
|---|---:|---:|---:|---:|---:|---:|
| A — deterministic (router + tools + existing handbook path; no RAG) | 11/35 | 8/12 | 0.566 ms | 16/23 | n/a | 0.6637 |
| B — retrieval (BM25, direct source quote) | 29/35 | 9/12 | 0.149 ms | 19/23 | n/a | **0.8963** |
| C — rag_llm (BM25 + StubLLM, guardrail and grounding validation) | 29/35 | 9/12 | 0.416 ms | 19/23 | 35/35 | 0.8958 |

Option B leads slightly on offline latency while tying C on accuracy and citation coverage. C's injected outage tests confirm that the current answerer returns its retrieval fallback instead of crashing.

### Weight sensitivity

The balanced weights and two alternative weight sets all sum to 1.00. The winner stays B, so the recommendation is stable across these checks.

| Scenario | Correctness | Efficiency | Reliability | Explainability | A score | B score | C score | Winner |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Balanced | 0.40 | 0.20 | 0.20 | 0.20 | 0.6637 | **0.8963** | 0.8958 | B retrieval |
| Correctness first | 0.55 | 0.15 | 0.15 | 0.15 | 0.5764 | **0.8794** | 0.8790 | B retrieval |
| Efficiency first | 0.25 | 0.45 | 0.15 | 0.15 | 0.7804 | **0.9304** | 0.9292 | B retrieval |

## Reproduction

From the repository root, run:

```powershell
.\.venv\Scripts\python.exe eval/evaluate_matrix.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_eval_matrix.py
.\.venv\Scripts\ruff.exe check eval/evaluate_matrix.py tests/test_eval_matrix.py
```

The script prints the complete evidence and decision matrix as JSON. Latency is machine- and load-dependent; the accuracy, refusal, citation, and fallback counts are determined by the checked-in cases and current code paths.
