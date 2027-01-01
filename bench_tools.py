"""Command-line helpers for running a real benchmark on your own data.

    python -m app.bench_tools import   --email you@example.com --file responses.csv
    python -m app.bench_tools evaluate --email you@example.com --rubric 1 [--limit 50] [--task 2]

Then label in the dashboard (Label tab) and read the report in the Quality tab. See docs/BENCHMARK.md.
"""
import argparse
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bench_csv import parse_import_csv
from app.config import settings
from app.db import Base, SessionLocal, engine
from app.judge.service import run_evaluation
from app.models import Evaluation, Response, Rubric, Task, User


def import_rows(db: Session, org_id: int, rows: list[dict]) -> dict:
    tasks: dict[str, Task] = {}
    created = reused = 0
    for row in rows:
        task = tasks.get(row["task_title"])
        if task is None:
            task = db.scalar(select(Task).where(Task.org_id == org_id, Task.title == row["task_title"]))
            if task is None:
                task = Task(org_id=org_id, title=row["task_title"], prompt=row["prompt"], task_type=row["task_type"])
                db.add(task)
                db.flush()
                created += 1
            else:
                reused += 1
            tasks[row["task_title"]] = task
        db.add(Response(org_id=org_id, task_id=task.id, author_type=row["author_type"],
                        author_label=row["author_label"], content=row["content"]))
    db.commit()
    return {"tasks_created": created, "tasks_reused": reused, "responses_created": len(rows)}


def evaluate(db: Session, rubric: Rubric, client, *, limit: int, task_id: int | None = None, max_attempts: int = 3,
             out=print) -> dict:
    """Judge every response that has no pending/running/done evaluation for this rubric yet."""
    have = select(Evaluation.response_id).where(
        Evaluation.rubric_id == rubric.id, Evaluation.status.in_(("pending", "running", "done"))
    )
    query = select(Response).where(Response.org_id == rubric.org_id, Response.id.not_in(have)).order_by(Response.id)
    if task_id is not None:
        query = query.where(Response.task_id == task_id)
    todo = db.scalars(query.limit(limit)).all()
    counts = {"done": 0, "failed": 0}
    for n, response in enumerate(todo, start=1):
        ev = Evaluation(org_id=rubric.org_id, response_id=response.id, rubric_id=rubric.id, status="pending")
        db.add(ev)
        db.commit()
        result = run_evaluation(db, ev.id, client, max_attempts)
        counts[result.status] = counts.get(result.status, 0) + 1
        detail = f"score {result.normalized_score:.2f}" if result.normalized_score is not None else f"({result.error})"
        out(f"[{n}/{len(todo)}] response #{response.id}: {result.status} {detail}")
    return {"evaluated": len(todo), **counts}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.bench_tools", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    imp = sub.add_parser("import", help="import tasks and responses from a CSV file")
    imp.add_argument("--email", required=True, help="email of an existing user: their organization receives the data")
    imp.add_argument("--file", required=True)
    ev = sub.add_parser("evaluate", help="run the LLM judge on every response not yet evaluated")
    ev.add_argument("--email", required=True)
    ev.add_argument("--rubric", type=int, required=True)
    ev.add_argument("--limit", type=int, default=1000)
    ev.add_argument("--task", type=int, default=None, help="only this task id")
    args = parser.parse_args(argv)

    if settings.auto_create_tables:
        Base.metadata.create_all(engine)
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == args.email.lower()))
        if user is None:
            print(f"No user with email {args.email}. Register in the dashboard first.")
            return 1

        if args.command == "import":
            with open(args.file, encoding="utf-8-sig", newline="") as fh:
                rows, errors = parse_import_csv(fh.read())
            if errors:
                print("Nothing was imported. Fix these problems and try again:")
                for message in errors[:30]:
                    print("  -", message)
                return 1
            print("Imported:", import_rows(db, user.org_id, rows))
            return 0

        rubric = db.get(Rubric, args.rubric)
        if rubric is None or rubric.org_id != user.org_id:
            print(f"Rubric {args.rubric} not found in your organization.")
            return 1
        if settings.judge_provider != "gemini":
            print(f"WARNING: JUDGE_PROVIDER={settings.judge_provider}. These scores are NOT meaningful for a benchmark.")
        from app.judge.factory import get_judge_client

        print("Result:", evaluate(db, rubric, get_judge_client(), limit=args.limit, task_id=args.task,
                                  max_attempts=settings.judge_max_attempts))
        return 0


if __name__ == "__main__":
    sys.exit(main())
