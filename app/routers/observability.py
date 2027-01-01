from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, get_owned
from app.models import Evaluation, LlmCall, User
from app.schemas import DashboardSummaryOut, LlmCallOut, UsageOut
from app.stats_service import dashboard_summary, usage_report

router = APIRouter(tags=["observability"])
_DASHBOARD = Path(__file__).resolve().parent.parent / "static" / "dashboard.html"
_DASHBOARD_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self' 'unsafe-inline' https://unpkg.com; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


@router.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
def dashboard_page():
    """The dashboard is a static page; it signs in through the normal API and holds the token in sessionStorage."""
    return HTMLResponse(_DASHBOARD.read_text(encoding="utf-8"), headers=_DASHBOARD_HEADERS)


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return dashboard_summary(db, user.org_id)


@router.get("/stats/usage", response_model=UsageOut)
def usage(days: int = Query(30, ge=1, le=365), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Judge-model calls over the last N days: success rate, latency percentiles, tokens, estimated cost."""
    return usage_report(db, user.org_id, days)


@router.get("/evaluations/{evaluation_id}/trace", response_model=list[LlmCallOut])
def evaluation_trace(evaluation_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Every judge call behind one evaluation: attempt, outcome, latency, tokens, cost."""
    ev = get_owned(db, Evaluation, evaluation_id, user.org_id)
    return db.scalars(select(LlmCall).where(LlmCall.evaluation_id == ev.id).order_by(LlmCall.id)).all()
