# Lab 8: Black-box test plan (TV5, issue #61)

## Scope and method

Equivalence partitioning groups inputs that should produce the same kind of outcome. Boundary value analysis then checks limits and values next to them, where an incorrect comparison can change the outcome. This plan has **27 cases**: 9 for tuition, 8 for question input, 7 for feedback, and 3 for the RAG score. Each ID maps to one parametrized case in [test_blackbox_boundaries.py](../../tests/test_blackbox_boundaries.py).

- **Normal:** a representative value in a valid class.
- **Boundary:** a value at or next to a limit, including values just outside the valid range.
- **Error:** invalid content or input that requires rejection even when its length is valid.

| Interface | Equivalence classes and boundaries |
|---|---|
| Tuition | Credits below 1, within 1–30, and above 30. Retake below 0 versus nonnegative in the calculator; the tool schema also rejects retake above 30. |
| Question input | Empty, nonempty and within limit, and over limit. The UI also rejects whitespace-only and accented Vietnamese input; the schema only checks the raw message length. |
| Feedback | Ratings below −1, in {−1, 0, 1}, and above 1. When present, comments of length at most 500 versus longer comments. |
| RAG | With one retrieved result and threshold 2.0: score below 2.0 versus score at or above 2.0. The test controls the score and uses a local deterministic provider. |

## Tuition: calculator and tool schema

All calculator cases use 450,000 VND per regular credit, retake multiplier 1.5, and a maximum of 30 regular credits. The two columns distinguish the public Python calculator and the tool schema. The latter is used by the tool entry point before calculation.

| ID | Type | Input (credits, retake) | Expected calculator result | Expected FeeArgs result | Catches |
|---|---|---|---|---|---|
| FEE-01 | Boundary | (0, 0) | InvalidRequest: credits out of range | Reject credits | Accepts 0 regular credits. |
| FEE-02 | Boundary | (1, 0) | 450,000 VND | Accept | Exclusive lower bound, or accidentally rejects zero retake. |
| FEE-03 | Normal | (18, 0) | 8,100,000 VND | Accept | Wrong regular-credit rate or an unwarranted retake charge. |
| FEE-04 | Boundary | (30, 0) | 13,500,000 VND | Accept | Exclusive upper bound on regular credits. |
| FEE-05 | Boundary | (31, 0) | InvalidRequest: credits out of range | Reject credits | Off-by-one error permits 31 regular credits. |
| FEE-06 | Error | (1, −1) | InvalidRequest: negative retake | Reject retake | Missing lower bound or subtraction of tuition for negative retake. |
| FEE-07 | Boundary | (1, 30) | 20,700,000 VND | Accept | Exclusive retake cap in the schema, or wrongly caps credits plus retake at 30. |
| FEE-08 | Boundary | (1, 31) | 21,375,000 VND | Reject retake | Missing schema cap or accidentally changing the direct calculator's current policy. |
| FEE-09 | Normal | (18, 2) | 9,450,000 VND | Accept | Retake multiplier omitted or applied to the wrong credits. |

Zero retake is tested with valid credit values, so a credit validation error cannot mask it. The calculator currently has no upper retake cap; this plan records the difference. A uniform cap would be a separate production change.

## Question input: UI versus API schema

The UI checks stripped text and detects accented Vietnamese after NFC normalization. ChatRequest checks the raw message length (1–2,000 characters), not language. Schema acceptance does not mean the service will answer the question.

| ID | Type | Input | Expected UI result | Expected ChatRequest result | Catches |
|---|---|---|---|---|---|
| CHAT-01 | Boundary | Empty string (0) | Ask the user to type a question | Reject message | Missing minimum-length validation. |
| CHAT-02 | Boundary | One ASCII character | Accept | Accept | Minimum length incorrectly set to 2. |
| CHAT-03 | Boundary | 2,000 ASCII characters | Accept | Accept | UI compares with >= instead of >, or schema cap too low. |
| CHAT-04 | Boundary | 2,001 ASCII characters | Show maximum-length error | Reject message | Missing or off-by-one maximum. |
| CHAT-05 | Error | Space, tab, newline, space | Ask the user to type a question | Accept raw text | UI fails to strip whitespace; checks the two layers separately. |
| CHAT-06 | Error | “Tôi muốn hỏi học phí.” | Show English-only notice | Accept raw text | UI language validation removed or wrongly moved into the schema. |
| CHAT-07 | Error | Accented Vietnamese using decomposed Unicode | Show English-only notice | Accept raw text | Missing normalization lets equivalent accented text bypass the UI check. |
| CHAT-08 | Boundary | One leading space plus 2,000 ASCII characters | Accept after stripping for validation | Reject raw length (2,001) | UI measures raw instead of stripped length, or schema silently trims. |

## Feedback

Each case passes a valid request ID. The rating cases omit the optional comment; the comment cases fix rating at 0.

| ID | Type | Input | Expected FeedbackIn result | Catches |
|---|---|---|---|---|
| FB-01 | Boundary | Rating −2 | Reject rating | Lower bound accidentally allows −2. |
| FB-02 | Boundary | Rating −1 | Accept unchanged | Exclusive lower bound or accidental rejection of thumbs down. |
| FB-03 | Normal | Rating 0 | Accept unchanged | Neutral rating omitted or treated as missing. |
| FB-04 | Boundary | Rating 1 | Accept unchanged | Exclusive upper bound or accidental rejection of thumbs up. |
| FB-05 | Boundary | Rating 2 | Reject rating | Upper bound accidentally allows 2. |
| FB-06 | Boundary | Comment length 500 | Accept unchanged | Exclusive maximum or premature truncation. |
| FB-07 | Boundary | Comment length 501 | Reject comment | Missing or off-by-one comment cap. |

## RAG retrieval threshold

All cases call RagAnswerer.answer with the same question and retrieved passage. The index returns one fixed score; the local stub produces a grounded answer when called. This separates the threshold rule from search ranking and model behavior.

| ID | Type | Score | Expected response | Catches |
|---|---|---:|---|---|
| RAG-01 | Boundary | 1.999 | Abstain, escalate, no sources, confidence 0; no provider call | Wrong threshold, rounding up before comparison, or calls the model before checking. |
| RAG-02 | Boundary | 2.0 | LLM path, known source, no escalation; one provider call | Compares with <= instead of < and wrongly rejects equality. |
| RAG-03 | Boundary | 2.001 | LLM path, known source, no escalation; one provider call | Reversed comparison or a cutoff higher than specified. |

## Run and carry forward to Lab 9

From the repository root, with requirements installed:

    pytest -q tests/test_blackbox_boundaries.py
    ruff check tests/test_blackbox_boundaries.py

Use the same test IDs for the Lab 9 regression suite. These tests do not call a live LLM or verify HTTP responses; they exercise the public functions, schemas, and answerer directly.
