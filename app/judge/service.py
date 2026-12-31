import time

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.judge.client import JudgeClient, JudgeClientError
from app.judge.parsing import ScoreValidationError, parse_judge_output
from app.judge.prompt import build_prompt
from app.models import Evaluation, Response, Rubric, Task
from app.sandbox.service import latest_test_summary


def run_evaluation(
    db: Session, evaluation_id: int, client: JudgeClient, max_attempts: int = 3, sleep=time.sleep
) -> Evaluation | None:
    """Run one evaluation. Safe to call twice: only a 'pending' evaluation is claimed (atomic UPDATE)."""
    claim = db.execute(
        update(Evaluation)
        .where(Evaluation.id == evaluation_id, Evaluation.status == "pending")
        .values(status="running", attempts=0, error=None, judge_model=client.name)
    )
    db.commit()
    ev = db.get(Evaluation, evaluation_id)
    if ev is None:
        return None
    db.refresh(ev)
    if claim.rowcount != 1:
        return ev  # already running/done/failed: nothing to do

    try:
        response = db.get(Response, ev.response_id)
        rubric = db.get(Rubric, ev.rubric_id)
        task = db.get(Task, response.task_id)
        test_summary = latest_test_summary(db, response.id)
        feedback, last_error = None, "Unknown error"
        for attempt in range(1, max_attempts + 1):
            ev.attempts = attempt
            db.commit()
            prompt = build_prompt(task.prompt, response.content, rubric.criteria, feedback, test_summary)
            try:
                raw = client.generate(prompt)
                items, norm = parse_judge_output(raw, rubric.criteria)
            except ScoreValidationError as exc:
                last_error, feedback = f"Invalid judge output: {exc}", str(exc)
            except JudgeClientError as exc:
                last_error, feedback = f"Judge call failed: {exc}", None
                if attempt < max_attempts:
                    sleep(min(2**attempt, 10))
            else:
                ev.scores = {"criteria": items}
                ev.normalized_score = norm
                ev.status, ev.error = "done", None
                db.commit()
                return ev
        ev.status, ev.error = "failed", last_error
        db.commit()
        return ev
    except Exception:
        ev.status, ev.error = "failed", "Internal error"
        db.commit()
        raise
