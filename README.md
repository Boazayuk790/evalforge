# EvalForge

Open-source AI evaluation and data-quality platform: score human and LLM outputs at scale,
measure judge reliability against human gold labels, and (coming) detect low-quality or fraudulent submissions.

## Status
- Phase 1: auth, multi-tenancy, roles, tasks/responses/rubrics, audit log.
- Phase 2: rubric-based LLM judge (Gemini) with strict JSON validation + retries, Celery worker,
  Alembic migrations, human gold scores, judge calibration metrics (MAE, bias, Pearson, Spearman).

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

## Known limits (planned)
Single judge per evaluation, stuck-`running` recovery after worker crash, login rate limiting, refresh tokens.

## Roadmap
1. Foundation (done) 2. LLM judge + calibration (done) 3. Agreement metrics (kappa/alpha) + reviewer reliability
4. Code sandbox 5. Fraud / AI-text detection 6. Dashboard + observability 7. Benchmark + write-up
