import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, dispatch, models
from app.db import get_db
from app.deps import WRITERS, current_user, get_owned, require_roles
from app.schemas import CodeRunOut, TestCaseCreate, TestCaseOut

router = APIRouter(tags=["code"])
log = logging.getLogger(__name__)
MAX_CASES = 50


def _count_cases(db: Session, task_id: int) -> int:
    return db.scalar(select(func.count()).select_from(models.TestCase).where(models.TestCase.task_id == task_id)) or 0


@router.post("/tasks/{task_id}/test-cases", response_model=TestCaseOut, status_code=201)
def add_test_case(
    task_id: int, body: TestCaseCreate, user: models.User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)
):
    task = get_owned(db, models.Task, task_id, user.org_id)
    if task.task_type != "code":
        raise HTTPException(409, "Test cases only apply to code tasks")
    if _count_cases(db, task.id) >= MAX_CASES:
        raise HTTPException(409, f"A task can have at most {MAX_CASES} test cases")
    case = models.TestCase(org_id=user.org_id, task_id=task.id, **body.model_dump())
    db.add(case)
    db.flush()
    audit.record(db, user.org_id, user.id, "create", "test_case", case.id)
    db.commit()
    return case


@router.get("/tasks/{task_id}/test-cases", response_model=list[TestCaseOut])
def list_test_cases(task_id: int, user: models.User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    """Hidden tests: only staff and above can read them."""
    task = get_owned(db, models.Task, task_id, user.org_id)
    return db.scalars(select(models.TestCase).where(models.TestCase.task_id == task.id).order_by(models.TestCase.id)).all()


@router.delete("/test-cases/{test_case_id}")
def delete_test_case(
    test_case_id: int, user: models.User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)
):
    case = get_owned(db, models.TestCase, test_case_id, user.org_id)
    db.delete(case)
    audit.record(db, user.org_id, user.id, "delete", "test_case", test_case_id)
    db.commit()
    return {"deleted": test_case_id}


def _enqueue(run_id: int) -> None:
    try:
        dispatch.enqueue_code_run(run_id)
    except Exception:  # queue down must not lose the request; the run stays 'pending'
        log.exception("Could not enqueue code run %s", run_id)


@router.post("/responses/{response_id}/code-runs", response_model=CodeRunOut, status_code=201)
def create_code_run(
    response_id: int, user: models.User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)
):
    response = get_owned(db, models.Response, response_id, user.org_id)
    task = db.get(models.Task, response.task_id)
    if task.task_type != "code":
        raise HTTPException(409, "Code runs only apply to code tasks")
    if _count_cases(db, task.id) == 0:
        raise HTTPException(409, "Task has no test cases")
    run = models.CodeRun(org_id=user.org_id, response_id=response.id, status="pending")
    db.add(run)
    db.flush()
    audit.record(db, user.org_id, user.id, "create", "code_run", run.id)
    db.commit()
    _enqueue(run.id)
    db.refresh(run)
    return run


@router.get("/responses/{response_id}/code-runs", response_model=list[CodeRunOut])
def list_code_runs(response_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    response = get_owned(db, models.Response, response_id, user.org_id)
    return db.scalars(
        select(models.CodeRun).where(models.CodeRun.response_id == response.id).order_by(models.CodeRun.id)
    ).all()


@router.get("/code-runs/{run_id}", response_model=CodeRunOut)
def get_code_run(run_id: int, user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    return get_owned(db, models.CodeRun, run_id, user.org_id)
