from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.calibration import calibrate
from app.db import get_db
from app.deps import WRITERS, current_user, get_owned, require_roles
from app.judge.parsing import ScoreValidationError, normalized_score, validate_scores
from app.models import HumanScore, Response, Rubric, Task, User
from app.schemas import CalibrationOut, HumanScoreCreate, HumanScoreOut, LabelQueueOut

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


@router.get("/rubrics/{rubric_id}/label-queue", response_model=LabelQueueOut)
def label_queue(
    rubric_id: int,
    task_id: int | None = Query(None),
    user: User = Depends(require_roles(*WRITERS)),
    db: Session = Depends(get_db),
):
    """The next response this user has not scored yet, for blind labeling.

    Deliberately shows no judge score, author type or author label: seeing them would bias the human label.
    """
    rubric = get_owned(db, Rubric, rubric_id, user.org_id)
    base = select(Response).where(Response.org_id == user.org_id)
    if task_id is not None:
        get_owned(db, Task, task_id, user.org_id)
        base = base.where(Response.task_id == task_id)
    mine = select(HumanScore.response_id).where(
        HumanScore.org_id == user.org_id, HumanScore.rubric_id == rubric.id, HumanScore.scorer_id == user.id
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    labeled = db.scalar(select(func.count()).select_from(base.where(Response.id.in_(mine)).subquery())) or 0
    nxt = db.scalars(base.where(Response.id.not_in(mine)).order_by(Response.id).limit(1)).first()
    item = None
    if nxt is not None:
        task = db.get(Task, nxt.task_id)
        item = {"response_id": nxt.id, "task_id": task.id, "task_title": task.title, "task_prompt": task.prompt,
                "content": nxt.content}
    return {"rubric_id": rubric.id, "criteria": rubric.criteria, "progress": {"labeled": labeled, "total": total},
            "item": item}
