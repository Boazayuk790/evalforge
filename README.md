# EvalForge

Open-source AI evaluation and data-quality platform: score human and LLM outputs at scale,
measure judge reliability against human gold labels, and (coming) detect low-quality or fraudulent submissions.

## Status
- Phase 1: auth, multi-tenancy, roles, tasks/responses/rubrics, audit log.
- Phase 2: rubric-based LLM judge (Gemini) with strict JSON validation + retries, Celery worker,
  Alembic migrations, human gold scores, judge calibration metrics (MAE, bias, Pearson, Spearman).
- Phase 3: agreement statistics (Cohen's weighted kappa, Krippendorff's alpha), reviewer reliability with
  outlier flagging, and judge drift detection.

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

## Known limits (planned)
Single judge per evaluation, stuck-`running` recovery after worker crash, login rate limiting, refresh tokens.

## Roadmap
1. Foundation (done) 2. LLM judge + calibration (done) 3. Agreement metrics + reviewer reliability + drift (done)
4. Code sandbox 5. Fraud / AI-text detection 6. Dashboard + observability 7. Benchmark + write-up
