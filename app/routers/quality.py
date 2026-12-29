from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import current_user, get_owned
from app.models import Rubric, User
from app.quality_service import drift_report, reliability_report
from app.schemas import DriftOut, ReliabilityOut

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
