"""Fill the database with SYNTHETIC demo data so the dashboard has something to show:

    python -m app.seed

All scores are generated from invented 'true quality' values (see app/seed_data.py). They demonstrate what the
platform reports; they are NOT results for any real judge model.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import (CodeRun, Evaluation, HumanScore, LlmCall, Organization, Response, Rubric, Task, TestCase,
                        User)
from app.security import hash_password
from app.seed_data import generate_dataset

DEMO_EMAIL = "demo@evalforge.dev"
DEMO_PASSWORD = "demo-password-123"
STAFF_EMAILS = {"scorer1": "scorer1@evalforge.dev", "scorer2": "scorer2@evalforge.dev",
                "scorer3": "scorer3@evalforge.dev"}
JUDGE_MODEL = "demo-judge (synthetic)"


def seed(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    data = generate_dataset(now)

    org = Organization(name="EvalForge Demo (synthetic data)")
    db.add(org)
    db.flush()
    password_hash = hash_password(DEMO_PASSWORD)
    users = {"owner": User(org_id=org.id, email=DEMO_EMAIL, password_hash=password_hash, role="owner")}
    for key, email in STAFF_EMAILS.items():
        users[key] = User(org_id=org.id, email=email, password_hash=password_hash, role="staff")
    db.add_all(users.values())

    rubric = Rubric(org_id=org.id, name=data["rubric"]["name"], criteria=data["rubric"]["criteria"])
    tasks = [Task(org_id=org.id, **t) for t in data["tasks"]]
    db.add(rubric)
    db.add_all(tasks)
    db.flush()

    responses = [
        Response(org_id=org.id, task_id=tasks[r["task"]].id, author_type=r["author_type"],
                 author_label=r["author_label"], content=r["content"], created_at=now - timedelta(days=3))
        for r in data["responses"]
    ]
    db.add_all(responses)
    db.flush()

    for h in data["human"]:
        db.add(HumanScore(org_id=org.id, response_id=responses[h["response"]].id, rubric_id=rubric.id,
                          scorer_id=users[h["scorer"]].id, scores=h["items"], normalized_score=h["normalized"],
                          created_at=h["created_at"]))

    for e in data["evaluations"]:  # chronological, so ids follow time
        ev = Evaluation(org_id=org.id, response_id=responses[e["response"]].id, rubric_id=rubric.id, status=e["status"],
                        scores={"criteria": e["items"]} if e["items"] else None, judge_model=JUDGE_MODEL,
                        attempts=len(e["calls"]), error=e["error"], normalized_score=e["normalized"],
                        created_at=e["created_at"])
        db.add(ev)
        db.flush()
        for attempt, call in enumerate(e["calls"], start=1):
            db.add(LlmCall(org_id=org.id, evaluation_id=ev.id, attempt=attempt, model=JUDGE_MODEL,
                           latency_ms=call["latency_ms"], prompt_tokens=call["prompt_tokens"],
                           completion_tokens=call["completion_tokens"], cost_usd=None, status=call["status"],
                           error=call["error"], created_at=e["created_at"] + timedelta(seconds=attempt)))

    code = data["code_task"]
    code_task = Task(org_id=org.id, title=code["title"], prompt=code["prompt"], task_type="code")
    db.add(code_task)
    db.flush()
    for n, (stdin, expected) in enumerate(code["tests"], start=1):
        db.add(TestCase(org_id=org.id, task_id=code_task.id, name=f"case {n}", stdin=stdin, expected_stdout=expected))
    code_responses = [
        Response(org_id=org.id, task_id=code_task.id, author_type=a, author_label=label, content=content,
                 created_at=now - timedelta(days=1))
        for a, label, content, _kind in data["code_responses"]
    ]
    db.add_all(code_responses)
    db.flush()
    for run in data["code_runs"]:
        db.add(CodeRun(org_id=org.id, response_id=code_responses[run["code_index"]].id, status="done",
                       passed=run["passed"], total=run["total"], score=run["score"], results=run["results"],
                       created_at=run["created_at"]))
    db.commit()
    return {"org_id": org.id, "responses": len(responses) + len(code_responses), "evaluations": len(data["evaluations"]),
            "human_scores": len(data["human"])}


def seed_if_empty() -> bool:
    """Seed once. Returns True when data was created, False when the demo account already exists."""
    if settings.auto_create_tables:
        Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == DEMO_EMAIL)) is not None:
            return False
        seed(db)
        return True


def main() -> None:
    if seed_if_empty():
        print("Demo data created (SYNTHETIC: invented scores, not real judge results).")
    else:
        print("Demo data already exists; nothing changed.")
    print(f"Sign in at /dashboard with  {DEMO_EMAIL}  /  {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
