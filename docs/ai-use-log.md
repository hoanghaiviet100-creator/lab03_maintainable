# AI Use Log

| Date | Task / Feature | AI Tool | Prompt Summary | Modifications Made |
| :--- | :--- | :--- | :--- | :--- |
| 2026-10-26 | Lab 3 Refactoring | Gemini | "Refactor monolith into assistant_core package" | Reviewed and validated 10-step modular structure, typed models, and pytest suite. |
| 2026-10-26 | H1 Feature Extension | Gemini | "Add a help feature to assistant_core" | Enforced Intent enum routing, removed external dependencies, prevented PII logging, and added unit tests. |
| 2026-12-09 | Lab 8 H1 Edge-Case Proof (`parse_credits`) | Gemini | "Prove parse_credits with 5 edge-case tests (empty, zero, very large, Vietnamese, wrong type) + word numbers" | Added 6 tests in `tests/test_h1_edge_cases.py`; caught `AttributeError` on non-string input (`None`/`int`) and ignored word numbers (`"two retakes"`), fixed both in `src/assistant_core/tools.py` and `src/assistant_core/router.py` (`InvalidRequest` guard + `normalize_credit_words`). |
