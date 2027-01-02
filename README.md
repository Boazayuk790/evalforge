# EvalForge

**Open-source platform for evaluating AI outputs and the people and models that score them.**
It runs an LLM judge, calibrates it against blind human labels with confidence intervals, measures agreement between human scorers, flags judge drift, duplicates and unreliable scorers, and grades code inside a locked-down Docker sandbox.

> The bundled demo data is **synthetic**. Real benchmark numbers come from your own labels: see [docs/BENCHMARK.md](docs/BENCHMARK.md).
> Live demo: _add your deployed link here_ (see [docs/DEPLOY.md](docs/DEPLOY.md)). Benchmark results: _add BENCHMARK.md here once you have run it_.

## What it does

| Area | Capabilities |
|---|---|
| Judging | Rubric-based LLM judge (Gemini), strict JSON validation, retries with error feedback, prompt-injection guard, atomic claim so a job never runs twice |
| Calibration | Judge vs human gold scores: MAE, bias, Pearson, Spearman, quadratic-weighted kappa |
| Benchmark | Blind labeling UI, bootstrap 95% confidence intervals, error by score band, largest disagreements, honest caveats, export as markdown |
| Human agreement | Krippendorff's alpha, per-scorer gap to median consensus, outlier flagging, rubber-stamp detection |
| Monitoring | Judge drift detection, model-change alerts, per-call traces (latency, tokens, estimated cost), request IDs and JSON logs |
| Code grading | Hidden stdin/stdout tests run in a throwaway container (no network, read-only, non-root, memory/CPU/PID limits, timeout, output cap) |
| Integrity | Near-duplicate and renamed-code detection, weak AI-text signals, fairness audit of those signals |
| Platform | Multi-tenant organizations, roles (owner/manager/staff/viewer), audit log, Alembic migrations, React dashboard |

## Architecture

```mermaid
flowchart LR
  UI[React dashboard] --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  API --> Q[Redis + Celery]
  Q --> J[LLM judge]
  Q --> S[Docker sandbox]
  J --> DB
  S --> DB
```

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:QUEUE_MODE="inline"; $env:JUDGE_PROVIDER="fake"
python -m app.seed                 # synthetic demo data (login shown in the output)
uvicorn app.main:app --reload      # http://localhost:8000/dashboard  and  /docs
```

With Docker: `cp .env.example .env`, then `docker compose up --build` (API, worker, Postgres, Redis).
For the code sandbox run `docker pull python:3.12-slim` once and run the API on a machine with Docker Desktop.

## Tests

```powershell
pytest -q
```

205 tests, none needing an API key (8 of them run real Docker containers and skip when Docker is not running). The dashboard has a Node-based test that drives its UI code against a mocked API; it runs when Node.js is installed.
The statistics are validated against published reference values (Krippendorff's worked example: alpha 0.743 nominal / 0.849 interval; the textbook Cohen's kappa example: 0.4).

## API overview

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `GET /me`, `POST /users` |
| Data | `/tasks`, `/tasks/{id}/responses`, `/rubrics`, `/evaluations`, `POST /evaluations/{id}/retry` |
| Labels and quality | `GET /rubrics/{id}/label-queue`, `POST /responses/{id}/human-scores`, `/rubrics/{id}/calibration`, `/benchmark`, `/benchmark.md`, `/reliability`, `/drift`, `/scorer-integrity` |
| Code | `POST /tasks/{id}/test-cases`, `POST /responses/{id}/code-runs`, `GET /code-runs/{id}` |
| Integrity | `GET /tasks/{id}/integrity` |
| Observability | `GET /stats/usage`, `GET /evaluations/{id}/trace`, `GET /dashboard/summary`, `GET /dashboard` |

Interactive docs: `/docs`.

## Security model

- Every query is scoped to the caller's organization; tests try cross-tenant access on every resource.
- Passwords use scrypt; access tokens are short-lived JWTs; hidden test cases are readable only by staff and above.
- Submitted code never touches the host: see the flags in `app/sandbox/docker_sandbox.py` (and the regression tests that pin them).
- Public demos should set `ALLOW_REGISTRATION=0` and `JUDGE_PROVIDER=fake`.

## Known limitations

- **Drift detection** compares score distributions of different items; a fixed canary set re-scored regularly is the cleaner signal.
- **AI-text detection is weak evidence.** Only assistant boilerplate counts as "likely"; the fairness audit checks the heuristics do not unfairly target a group.
- **Docker shares the host kernel.** Use gVisor (`SANDBOX_RUNTIME=runsc`) or a dedicated VM before accepting untrusted public traffic. Hosts without Docker cannot run code.
- **Tenant isolation is enforced in application code**, not with database row-level security.
- One judge model per evaluation; no ensembles yet. No login rate limiting or refresh tokens yet.
- Tests run on SQLite; production targets PostgreSQL.

## Project layout

```
app/            API, judge, sandbox, integrity, statistics, dashboard (app/static)
migrations/     Alembic migrations
tests/          pytest suite and the Node dashboard test (tests/js)
docs/           benchmark protocol, deployment, demo script, write-up template, interview notes
```

## Documentation

[Benchmark protocol](docs/BENCHMARK.md) | [Deployment](docs/DEPLOY.md) | [Demo video script](docs/DEMO_SCRIPT.md) | [Write-up template](docs/WRITEUP_TEMPLATE.md) | [Interview notes](docs/INTERVIEW_NOTES.md)

