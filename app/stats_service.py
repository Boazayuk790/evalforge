"""Database-facing reports for the dashboard: usage (latency / tokens / cost) and an overview."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import usage
from app.models import CodeRun, Evaluation, HumanScore, LlmCall, Response, Rubric, Task


def usage_report(db: Session, org_id: int, days: int) -> dict:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    calls = db.scalars(
        select(LlmCall).where(LlmCall.org_id == org_id, LlmCall.created_at >= cutoff).order_by(LlmCall.id)
    ).all()
    rows = [
        {"date": c.created_at.date().isoformat(), "model": c.model, "status": c.status, "latency_ms": c.latency_ms,
         "prompt_tokens": c.prompt_tokens, "completion_tokens": c.completion_tokens, "cost_usd": c.cost_usd}
        for c in calls
    ]
    return {"days": days, **usage.summarize_calls(rows)}


def _count(db: Session, model, org_id: int) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.org_id == org_id)) or 0


def _by_status(db: Session, model, org_id: int) -> dict[str, int]:
    rows = db.execute(select(model.status, func.count()).where(model.org_id == org_id).group_by(model.status)).all()
    return {status: n for status, n in rows}


def dashboard_summary(db: Session, org_id: int) -> dict:
    mean_score = db.scalar(
        select(func.avg(Evaluation.normalized_score)).where(Evaluation.org_id == org_id, Evaluation.status == "done")
    )
    recent = db.scalars(
        select(Evaluation).where(Evaluation.org_id == org_id).order_by(Evaluation.id.desc()).limit(10)
    ).all()
    return {
        "counts": {
            "tasks": _count(db, Task, org_id),
            "responses": _count(db, Response, org_id),
            "rubrics": _count(db, Rubric, org_id),
            "human_scores": _count(db, HumanScore, org_id),
            "evaluations": _count(db, Evaluation, org_id),
            "code_runs": _count(db, CodeRun, org_id),
        },
        "evaluations_by_status": _by_status(db, Evaluation, org_id),
        "code_runs_by_status": _by_status(db, CodeRun, org_id),
        "mean_normalized_score": None if mean_score is None else round(mean_score, 4),
        "recent_evaluations": recent,
    }
