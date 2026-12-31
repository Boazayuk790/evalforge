from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import CodeRun, Response, Task, TestCase
from app.sandbox.docker_sandbox import SandboxLimits, run_python, sandbox_ready
from app.sandbox.grading import grade_case, summary_text


def _fail(db: Session, run: CodeRun, message: str) -> CodeRun:
    run.status, run.error = "failed", message
    db.commit()
    return run


def run_code_run(db: Session, run_id: int, runner=run_python, ready=sandbox_ready, limits=None) -> CodeRun | None:
    """Run every hidden test against the submission. Safe to call twice: only a 'pending' run is claimed."""
    limits = limits or SandboxLimits()
    claim = db.execute(
        update(CodeRun).where(CodeRun.id == run_id, CodeRun.status == "pending").values(status="running", error=None)
    )
    db.commit()
    run = db.get(CodeRun, run_id)
    if run is None:
        return None
    db.refresh(run)
    if claim.rowcount != 1:
        return run

    try:
        response = db.get(Response, run.response_id)
        task = db.get(Task, response.task_id)
        if task.task_type != "code":
            return _fail(db, run, "Task is not a code task")
        cases = db.scalars(select(TestCase).where(TestCase.task_id == task.id).order_by(TestCase.id)).all()
        if not cases:
            return _fail(db, run, "Task has no test cases")
        if len(response.content) > limits.max_code_chars:
            return _fail(db, run, f"Submission is longer than {limits.max_code_chars} characters")
        ok, reason = ready(limits.image)
        if not ok:
            return _fail(db, run, reason)

        results = []
        for number, case in enumerate(cases, 1):
            result = runner(response.content, case.stdin, limits)
            if result.status == "sandbox_error":
                return _fail(db, run, "Sandbox error: " + result.stderr[-300:])
            graded = grade_case(result, case.expected_stdout)
            graded["case"], graded["name"] = number, case.name
            results.append(graded)

        passed = sum(1 for r in results if r["passed"])
        run.results, run.passed, run.total = results, passed, len(results)
        run.score = round(passed / len(results), 4)
        run.status, run.error = "done", None
        db.commit()
        return run
    except Exception:
        run.status, run.error = "failed", "Internal error"
        db.commit()
        raise


def latest_test_summary(db: Session, response_id: int) -> str | None:
    """Trusted one-line test result for the judge prompt (built from our own data, never from the submission)."""
    run = db.scalars(
        select(CodeRun)
        .where(CodeRun.response_id == response_id, CodeRun.status == "done")
        .order_by(CodeRun.id.desc())
        .limit(1)
    ).first()
    if run is None:
        return None
    return summary_text(run.passed, run.total, run.results)
