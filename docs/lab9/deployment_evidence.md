# Lab 9 — deployment evidence

Tester: Pgkhiem31 (TV2) — 2026-12-10, Windows, Docker Desktop (Linux engine 29.9.3), Compose v5.7.0.

Verified from a fresh clone of `main` at `1c51a6dbd532e501e0525ec77abbda6604851e3f` in a separate temporary directory. Copied `.env.example` to `.env`; `git status --short` was empty and `git check-ignore .env` returned `.env`.

| Item | Evidence (link / screenshot / command output) |
|---|---|
| `docker compose up --build` works on a teammate's laptop | PASS — `docker compose -p lab09-pgkhiem31-evidence up --build -d --wait` exited 0; both images built and both services started. |
| `docker compose ps` shows api healthy | PASS — API `Up 7 seconds (healthy)` on port 8000; UI `Up 1 second` on port 8501. |
| UI answers a question inside containers | PASS — opened `http://localhost:8501`, selected “Tuition for 18 credits and 2 retake”, received “Your tuition is 9,450,000 VND.” Clicked 👍 and observed “✓ Thanks — feedback recorded.” |
| Volume persistence | PASS — same feedback ID, request ID, rating and creation timestamp before and after Compose down/up (see below). |
| CI green on the last PR | [PR #71](https://github.com/hoanghaiviet100-creator/lab03_maintainable/pull/71), merged; [test job](https://github.com/hoanghaiviet100-creator/lab03_maintainable/actions/runs/48267140755/job/148175343805) and [docker job](https://github.com/hoanghaiviet100-creator/lab03_maintainable/actions/runs/48267140755/job/148175713740) both SUCCESS on 2026-12-09. |
| image tags used for this release (e.g. 0.9) | `study-assistant-api:0.9` (`c190034b20f5`); Compose-built UI `lab09-pgkhiem31-evidence-ui:latest`, also tagged locally as `study-assistant-ui:0.9` (`0955ab4d234f`). |
| where the secrets live (not in the repo!) | Local ignored `.env`, injected into API by Compose `env_file`; `.dockerignore` excludes `.env`. For CI secrets use GitHub Actions Secrets when needed. No secret values in this report. |
| (if deployed) public / staging URL | Local development only: `http://localhost:8501` (UI), `http://localhost:8000` (API). |

## Volume persistence evidence

Before restarting, sent an authenticated `GET /v1/feedback` from inside the API container using the `X-API-Key` header with `API_ADMIN_KEY` read from the container environment. Output:

```text
HTTP 200
[{"request_id":"aa56451b87a7","rating":1,"comment":null,"id":1,"created_at":"2026-12-10T13:10:18.478366"}]
```

Restarted the isolated Compose project without deleting its named volume:

```powershell
docker compose -p lab09-pgkhiem31-evidence down
docker compose -p lab09-pgkhiem31-evidence up -d --wait
docker compose -p lab09-pgkhiem31-evidence ps
```

Both containers were removed and recreated. The API was healthy again and the named volume `lab09-pgkhiem31-evidence_assistant-data` remained mounted at `/data`.

Repeated the authenticated GET; actual output:

```text
HTTP 200
[{"request_id":"aa56451b87a7","rating":1,"comment":null,"id":1,"created_at":"2026-12-10T13:10:18.478366"}]
```

The feedback survived replacement of both containers. A host-side health request after restart returned `{"status":"ok","version":"1.0.0"}`.
