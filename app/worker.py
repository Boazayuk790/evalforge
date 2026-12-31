from celery import Celery

from app.config import settings
from app.db import SessionLocal
from app.judge.factory import get_judge_client
from app.judge.service import run_evaluation
from app.sandbox.service import run_code_run

celery_app = Celery("evalforge", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_acks_late = True
celery_app.conf.worker_prefetch_multiplier = 1


@celery_app.task(name="evalforge.run_evaluation")
def run_evaluation_task(evaluation_id: int) -> None:
    with SessionLocal() as db:
        run_evaluation(db, evaluation_id, get_judge_client(), settings.judge_max_attempts)


@celery_app.task(name="evalforge.run_code_run")
def run_code_run_task(run_id: int) -> None:
    with SessionLocal() as db:
        run_code_run(db, run_id)
