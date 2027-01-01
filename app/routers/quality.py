from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, get_owned
from app.models import Rubric, User
from app.benchmark import render_markdown
from app.benchmark_service import benchmark_report
from app.quality_service import drift_report, reliability_report
from app.schemas import BenchmarkOut, DriftOut, ReliabilityOut

router = APIRouter(tags=["quality"])


@router.get("/rubrics/{rubric_id}/reliability", response_model=ReliabilityOut)
def reliability(rubric_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return reliability_report(db, get_owned(db, Rubric, rubric_id, user.org_id))


@router.get("/rubrics/{rubric_id}/drift", response_model=DriftOut)
def drift(
    rubric_id: int,
    window: int = Query(30, ge=5, le=500),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    return drift_report(db, get_owned(db, Rubric, rubric_id, user.org_id), window)


@router.get("/rubrics/{rubric_id}/benchmark", response_model=BenchmarkOut)
def benchmark(rubric_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Judge-vs-human agreement with bootstrap confidence intervals, weak spots and caveats."""
    return benchmark_report(db, get_owned(db, Rubric, rubric_id, user.org_id))


@router.get("/rubrics/{rubric_id}/benchmark.md", response_class=PlainTextResponse)
def benchmark_markdown(rubric_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The same report as ready-to-publish markdown (save it as BENCHMARK.md in your repo)."""
    report = benchmark_report(db, get_owned(db, Rubric, rubric_id, user.org_id))
    return PlainTextResponse(render_markdown(report), media_type="text/markdown; charset=utf-8")
