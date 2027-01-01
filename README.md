# EvalForge

Open-source AI evaluation and data-quality platform: score human and LLM outputs at scale,
measure judge reliability against human gold labels, and (coming) detect low-quality or fraudulent submissions.

## Status
- Phase 1: auth, multi-tenancy, roles, tasks/responses/rubrics, audit log.
- Phase 2: rubric-based LLM judge (Gemini) with strict JSON validation + retries, Celery worker,
  Alembic migrations, human gold scores, judge calibration metrics (MAE, bias, Pearson, Spearman).
- Phase 3: agreement statistics (Cohen's weighted kappa, Krippendorff's alpha), reviewer reliability with
  outlier flagging, and judge drift detection.
- Phase 4: Docker code sandbox. Hidden stdin/stdout tests run submitted Python in a locked-down container;
  the pass rate is stored per run and given to the LLM judge as trusted evidence.
- Phase 5: integrity checks: near-duplicate / plagiarism detection (text and code), weak AI-text signals with a
  fairness audit, and rubber-stamping signals for human scorers.
- Phase 6: observability. Every judge call is traced (latency, tokens, estimated cost, outcome), requests carry an
  `X-Request-ID` with structured JSON logs, and a React dashboard shows it all at `/dashboard`.

## Run (Docker)
```bash
cp .env.example .env     # set GEMINI_API_KEY (or JUDGE_PROVIDER=fake for an offline demo judge)
docker compose up --build   # API: http://localhost:8000/docs
```
## Run without Docker (dev)
Set `QUEUE_MODE=inline` and `JUDGE_PROVIDER=fake`, then `uvicorn app.main:app --reload`.

## Test (no Docker, no API key, no network)
```bash
pip install -r requirements.txt
pytest -q
```

## How an evaluation flows
`POST /evaluations` -> saved as `pending` -> worker claims it atomically -> prompt built (submission treated
as untrusted data) -> judge output validated (every criterion, numeric, in range) -> up to N retries with
error feedback -> `done` with scores, or `failed` with the reason (`POST /evaluations/{id}/retry`).

## Calibration
Add human scores: `POST /responses/{id}/human-scores`. Then `GET /rubrics/{id}/calibration` reports how closely
the judge agrees with humans. Publish these numbers: they are the proof the judge can be trusted.

## Quality endpoints
- `GET /rubrics/{id}/calibration`: judge vs human gold scores (MAE, bias, correlations, weighted kappa).
- `GET /rubrics/{id}/reliability`: Krippendorff's alpha across human scorers (overall and per criterion) and
  per-scorer gaps to the median consensus; outliers are flagged (needs 3+ scorers with 5+ shared items).
- `GET /rubrics/{id}/drift?window=30`: compares the judge's latest evaluations with its own history
  (score shift, judge-model change, failure rate).

The statistics are validated against published reference values (Krippendorff's worked example: nominal 0.743,
interval 0.849; the textbook Cohen's kappa example: 0.4).

## Code sandbox
```bash
docker pull python:3.12-slim      # once
```
1. Create a task with `"task_type": "code"` and add hidden tests: `POST /tasks/{id}/test-cases`
   (`{"stdin": "1 2", "expected_stdout": "3"}`). Only staff and above can read them.
2. Submit a response (a Python program that reads stdin and prints to stdout).
3. `POST /responses/{id}/code-runs` runs every test; `GET /code-runs/{id}` shows pass/fail, status
   (`passed`, `wrong_output`, `timeout`, `killed`, `output_limit`, `runtime_error`) and runtime per test, never
   the inputs or expected outputs.
4. Evaluate the same response with the LLM judge: it receives e.g. "2 of 3 hidden tests passed" as trusted evidence.

**Security model.** Each test runs in its own throwaway container: no network, read-only filesystem, 16 MB tmpfs,
all capabilities dropped, non-root user, 128 MB memory, 64 processes, no host mounts, hard timeout, capped output.
Output is compared outside the container, so submitted code cannot tamper with the grader. Limits of the approach:
containers share the host kernel, so for hostile public traffic set `SANDBOX_RUNTIME=runsc` (gVisor) or use a
dedicated sandbox host/VM; and do not mount `docker.sock` into a network-facing container. In dev, run the API with
`QUEUE_MODE=inline` on the machine that has Docker Desktop.

## Integrity checks
- `GET /tasks/{id}/integrity?threshold=0.8`: near-duplicate pairs (word-shingle Jaccard; for code, names, comments
  and formatting are ignored, so renamed copies are caught), weak AI-text signals for human answers, and a
  fairness audit of those signals by `author_label`.
- `GET /rubrics/{id}/scorer-integrity`: human scorers who repeat identical scores, give every criterion the same
  score, or submit implausibly fast (needs 10+ submissions).

**These are review signals, not verdicts.** No detector can prove who wrote a text. Only assistant boilerplate
("As an AI language model...", "Here is a revised version...") counts as `likely`; style heuristics alone can reach
`possible` at most. The fairness report warns when a group of writers (e.g. non-native English speakers, if you
label them via `author_label`) is flagged at 2x the overall rate. Very short answers are not compared, and short
canonical code solutions can collide by chance.

## Dashboard and tracing
Open **http://localhost:8000/dashboard** and sign in (or create an organization). Tabs: overview with judge usage
(calls, success rate, p50/p95 latency, tokens, cost), calibration / reliability / drift per rubric, integrity reports
per task, and recent evaluations with a per-attempt trace.

- `GET /stats/usage?days=30`: judge-model success rate, latency percentiles, tokens, estimated cost, per-day series.
- `GET /evaluations/{id}/trace`: every judge call behind one evaluation (attempt, outcome, latency, tokens, cost).
- `GET /dashboard/summary`: counts, status breakdowns and recent evaluations for the signed-in organization.
- Every response carries `X-Request-ID` (a valid incoming id is reused, anything else is replaced) and each request
  writes one JSON log line with its latency.
- Cost is only estimated when you set `JUDGE_PRICE_INPUT_PER_M` / `JUDGE_PRICE_OUTPUT_PER_M` (USD per 1M tokens, from
  your provider's pricing page). Prices are never hard-coded because they change; without them cost shows `n/a`.

The dashboard is React 18 (pinned UMD build from unpkg) with no build step: one static file, served with a strict
CSP. `tests/js/dashboard_smoke.js` runs its real UI code under Node against a mocked API (login, every tab, traces,
401 sign-out); `pytest` runs it automatically when Node.js is installed.

## Known limits (planned)
Single judge per evaluation, stuck-`running` recovery after worker crash, login rate limiting, refresh tokens.

## Roadmap
1. Foundation (done) 2. LLM judge + calibration (done) 3. Agreement metrics + reviewer reliability + drift (done)
4. Code sandbox (done) 5. Fraud / AI-text detection (done) 6. Dashboard + observability (done) 7. Benchmark + write-up
