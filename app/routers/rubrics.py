from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.deps import WRITERS, current_user, get_owned, require_roles
from app.models import Rubric, User
from app.schemas import RubricCreate, RubricOut

router = APIRouter(prefix="/rubrics", tags=["rubrics"])


@router.post("", response_model=RubricOut, status_code=201)
def create(body: RubricCreate, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    rubric = Rubric(org_id=user.org_id, name=body.name, criteria=[c.model_dump() for c in body.criteria])
    db.add(rubric)
    db.flush()
    audit.record(db, user.org_id, user.id, "create", "rubric", rubric.id)
    db.commit()
    return rubric


@router.get("", response_model=list[RubricOut])
def list_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Rubric).where(Rubric.org_id == user.org_id).order_by(Rubric.id)).all()


@router.get("/{rubric_id}", response_model=RubricOut)
def get_one(rubric_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_owned(db, Rubric, rubric_id, user.org_id)
