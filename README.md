# Smart assistant — Unified Project (Labs 3–7)

## Setup
```
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt && pip install -e .
cp .env.example .env
```
## Run the API
```
uvicorn assistant_api.main:create_app --factory --reload
```
Open http://127.0.0.1:8000/docs for the interactive OpenAPI documentation.

## API contract (v1)
| Method | Path | Body | Success | Errors |
|---|---|---|---|---|
| GET | `/health` | — | 200 `{"status":"ok","version":...}` | — |
| POST | `/v1/chat` | `{"message": str 1–2000, "session_id": str}` | 200 `{answer, intent, sources[], degraded, request_id}` | 422 invalid, 429 rate limit |
| POST | `/v1/feedback` | `{"request_id": str, "rating": -1/0/1, "comment"?: str ≤500}` | 201 feedback with `id`, `created_at` | 422 |
| GET | `/v1/feedback` | header `X-API-Key` | 200 list | 401 |
| GET | `/v1/stats/intents` | header `X-API-Key` | 200 `[{intent, requests, avg_latency_ms, unresolved}]` | 401 |
| GET | `/v1/weather` | — | 200 `{temperature_c, wind_kmh, description, observed_at, stale}` | 503 upstream down |
| GET | `/v1/offices` | — | 200 `[{name, room, hours}]` sorted by name | — |

All errors use one shape: `{"error": {"code": "...", "message": "..."}}`.

## Database (Lab 5)
```
python scripts/migrate.py assistant.db      # apply sql/migrations in order
python scripts/seed.py assistant.db 300     # synthetic data only
sqlite3 assistant.db < sql/queries.sql      # the five queries + product questions
```
New endpoint: `GET /v1/stats/intents` (header `X-API-Key`). `POST /v1/feedback` now returns 404 for an unknown `request_id`.

## AI services (Lab 6)
Knowledge base: `data/kb/*.md` (chunked by heading). Prompt: `src/assistant_core/prompts/answer_v1.txt`.
```
LLM_PROVIDER=stub python -m assistant_core "I lost my student card"      # offline
LLM_PROVIDER=ollama LLM_MODEL=llama3.2 python -m assistant_core "..."     # local model (ollama pull llama3.2)
python eval/compare_paths.py                                              # deterministic vs retrieval vs LLM
```
`/v1/chat` responses now include `path` (deterministic | retrieval | llm | tool | abstain), `escalate` and `confidence`.

## User interface (Lab 7)
Start the API first, then in a second terminal:
```
streamlit run ui/app.py            # opens http://localhost:8501
```
The UI talks to the backend only through HTTP (`ui/api_client.py`). Set `ASSISTANT_API_URL` if the API is not on port 8000.

## Security & red teaming (Lab 8)
Deterministic guardrails in `src/assistant_core/guard.py` block prompt-injection attempts and private student-record queries before retrieval or any LLM call; secrets are hidden from `repr()` (`Field(repr=False)`) and never logged.
```
python redteam/run_redteam.py        # runs redteam/cases.jsonl (writes redteam/report.md)
pytest -q tests/test_security.py     # security & guardrail regression tests
```

## Containers & CI (Lab 9)
Run both API (`:8000`) and UI (`:8501`) with persistent SQLite storage (`assistant-data:/data`) while keeping `.env` out of images (`.dockerignore`):
```
docker compose up --build            # start API + UI containers
docker compose ps                    # verify api is healthy and ui is running
docker compose down                  # stop containers (volume is preserved)
python scripts/check_lab9.py         # offline self-check for Docker, Compose & CI
```
GitHub Actions CI (`.github/workflows/ci.yml`) runs `ruff check .`, `pytest -q`, `python redteam/run_redteam.py`, `python eval/compare_paths.py`, `python scripts/check_lab9.py`, and builds/smoke-tests the Docker images on pushes to `main` and pull requests. See `docs/runbook.md` for startup, health checks, and rollback steps.

## Tests
```
pytest -q                          # unit + API tests (external API mocked)
bash api-tests/curl_tests.sh       # manual tests against a running server
```
Postman / Bruno: import `api-tests/study-assistant.postman_collection.json`.
