from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import WRITERS, get_owned, require_roles
from app.integrity.service import scorer_integrity, task_integrity
from app.models import Rubric, Task, User
from app.schemas import IntegrityOut, ScorerIntegrityOut

router = APIRouter(tags=["integrity"])


@router.get("/tasks/{task_id}/integrity", response_model=IntegrityOut)
def task_report(
    task_id: int,
    threshold: float = Query(0.8, ge=0.5, le=1.0),
    user: User = Depends(require_roles(*WRITERS)),
    db: Session = Depends(get_db),
):
    """Near-duplicate answers, weak AI-text signals, and a fairness audit of those signals."""
    return task_integrity(db, get_owned(db, Task, task_id, user.org_id), threshold)


@router.get("/rubrics/{rubric_id}/scorer-integrity", response_model=ScorerIntegrityOut)
def scorer_report(rubric_id: int, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    """Rubber-stamping and click-through signals for human scorers."""
    return scorer_integrity(db, get_owned(db, Rubric, rubric_id, user.org_id))
