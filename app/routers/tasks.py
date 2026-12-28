from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.deps import WRITERS, current_user, get_owned, require_roles
from app.models import Response, Task, User
from app.schemas import ResponseCreate, ResponseOut, TaskCreate, TaskOut

router = APIRouter(tags=["tasks"])


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)):
    task = Task(org_id=user.org_id, **body.model_dump())
    db.add(task)
    db.flush()
    audit.record(db, user.org_id, user.id, "create", "task", task.id)
    db.commit()
    return task


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Task).where(Task.org_id == user.org_id).order_by(Task.id)).all()


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_owned(db, Task, task_id, user.org_id)


@router.post("/tasks/{task_id}/responses", response_model=ResponseOut, status_code=201)
def add_response(
    task_id: int, body: ResponseCreate, user: User = Depends(require_roles(*WRITERS)), db: Session = Depends(get_db)
):
    task = get_owned(db, Task, task_id, user.org_id)
    resp = Response(org_id=user.org_id, task_id=task.id, **body.model_dump())
    db.add(resp)
    db.flush()
    audit.record(db, user.org_id, user.id, "create", "response", resp.id)
    db.commit()
    return resp


@router.get("/tasks/{task_id}/responses", response_model=list[ResponseOut])
def list_responses(task_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = get_owned(db, Task, task_id, user.org_id)
    return db.scalars(select(Response).where(Response.task_id == task.id).order_by(Response.id)).all()
