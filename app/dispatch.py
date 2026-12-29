from app.config import settings


def enqueue_evaluation(evaluation_id: int) -> None:
    """Hand an evaluation to the judge. Mode comes from QUEUE_MODE: celery | inline | none."""
    mode = settings.queue_mode
    if mode == "none":
        return
    if mode == "inline":
        from app.db import SessionLocal
        from app.judge.factory import get_judge_client
        from app.judge.service import run_evaluation

        with SessionLocal() as db:
            run_evaluation(db, evaluation_id, get_judge_client(), settings.judge_max_attempts)
        return
    from app.worker import run_evaluation_task

    run_evaluation_task.delay(evaluation_id)
