from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.calibration import calibrate
from app.db import get_db
from app.deps import WRITERS, current_user, get_owned, require_roles
from app.judge.parsing import ScoreValidationError, normalized_score, validate_scores
from app.models import HumanScore, Response, Rubric, User
from app.schemas import CalibrationOut, HumanScoreCreate, HumanScoreOut

router = APIRouter(tags=["calibration"])


@router.post("/responses/{response_id}/human-scores", response_model=HumanScoreOut, status_code=201)
def add_human_score(
    response_id: int,
    body: HumanScoreCreate,
    user: User = Depends(require_roles(*WRITERS)),
    db: Session = Depends(get_db),
):
    response = get_owned(db, Response, response_id, user.org_id)
    rubric = get_owned(db, Rubric, body.rubric_id, user.org_id)
    try:
        items = validate_scores([s.model_dump() for s in body.scores], rubric.criteria)
    except ScoreValidationError as exc:
        raise HTTPException(422, str(exc))
    norm = normalized_score(items, rubric.criteria)
    row = db.scalar(
        select(HumanScore).where(
            HumanScore.response_id == response.id, HumanScore.rubric_id == rubric.id, HumanScore.scorer_id == user.id
        )
    )
    if row:  # a scorer re-scoring the same response replaces their earlier score
        row.scores, row.normalized_score = items, norm
    else:
        row = HumanScore(
            org_id=user.org_id, response_id=response.id, rubric_id=rubric.id, scorer_id=user.id,
            scores=items, normalized_score=norm,
        )
        db.add(row)
    db.flush()
    audit.record(db, user.org_id, user.id, "upsert", "human_score", row.id)
    db.commit()
    return row


@router.get("/rubrics/{rubric_id}/calibration", response_model=CalibrationOut)
def rubric_calibration(rubric_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rubric = get_owned(db, Rubric, rubric_id, user.org_id)
    return calibrate(db, rubric)
