# EvalForge

Open-source AI evaluation and data-quality platform: score human and LLM outputs at scale,
measure judge and reviewer reliability, and detect low-quality or fraudulent submissions.

## Status
Phase 1 (foundation): auth, multi-tenancy, roles, tasks/responses/rubrics, evaluation records, audit log, tests, CI.

## Run
```bash
cp .env.example .env
docker compose up --build        # API on http://localhost:8000/docs
```
## Test (no Docker needed)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

## Roadmap
1. Foundation (done) 2. LLM judge + calibration 3. Agreement metrics + reviewer reliability
4. Code sandbox 5. Fraud / AI-text detection 6. Dashboard + observability 7. Benchmark + write-up
