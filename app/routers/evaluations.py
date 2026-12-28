from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.deps import WRITERS, current_user, get_owned, require_roles
from app.models import Evaluation, Response, Rubric, User
from app.schemas import EvaluationCreate, EvaluationOut

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.post("", response_model=EvaluationOut, status_code=201)
def create(body: EvaluationCreate, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    # Both referenced objects must belong to the caller's org (cross-tenant ids -> 404).
    response = get_owned(db, Response, body.response_id, user.org_id)
    rubric = get_owned(db, Rubric, body.rubric_id, user.org_id)
    ev = Evaluation(org_id=user.org_id, response_id=response.id, rubric_id=rubric.id, status="pending")
    db.add(ev)
    db.flush()
    audit.record(db, user.org_id, user.id, "create", "evaluation", ev.id)
    db.commit()
    # Phase 2: enqueue a Celery job here to run the LLM judge.
    return ev


@router.get("", response_model=list[EvaluationOut])
def list_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Evaluation).where(Evaluation.org_id == user.org_id).order_by(Evaluation.id)).all()


@router.get("/{evaluation_id}", response_model=EvaluationOut)
def get_one(evaluation_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_owned(db, Evaluation, evaluation_id, user.org_id)
