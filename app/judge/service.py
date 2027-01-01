import time

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.judge.client import JudgeClient, JudgeClientError
from app.judge.parsing import ScoreValidationError, parse_judge_output
from app.judge.prompt import build_prompt
from app import usage
from app.models import Evaluation, LlmCall, Response, Rubric, Task
from app.sandbox.service import latest_test_summary


def _trace(db: Session, ev: Evaluation, attempt: int, client: JudgeClient, started: float, status: str, error) -> None:
    """Record one judge call (latency, tokens, estimated cost, outcome). Committed with the attempt."""
    meta = client.last_usage or {}
    prompt_tokens, completion_tokens = meta.get("prompt_tokens"), meta.get("completion_tokens")
    db.add(LlmCall(
        org_id=ev.org_id, evaluation_id=ev.id, attempt=attempt, model=client.name,
        latency_ms=int((time.perf_counter() - started) * 1000),
        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
        cost_usd=usage.estimate_cost(prompt_tokens, completion_tokens, *usage.current_prices()),
        status=status, error=(error or None) and str(error)[:200],
    ))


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
            started = time.perf_counter()
            try:
                raw = client.generate(prompt)
            except JudgeClientError as exc:
                _trace(db, ev, attempt, client, started, "error", str(exc))
                last_error, feedback = f"Judge call failed: {exc}", None
                if attempt < max_attempts:
                    sleep(min(2**attempt, 10))
                continue
            try:
                items, norm = parse_judge_output(raw, rubric.criteria)
            except ScoreValidationError as exc:
                _trace(db, ev, attempt, client, started, "invalid_output", str(exc))
                last_error, feedback = f"Invalid judge output: {exc}", str(exc)
                continue
            _trace(db, ev, attempt, client, started, "ok", None)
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
