from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Organization
from app.seed import DEMO_EMAIL, DEMO_PASSWORD, STAFF_EMAILS, seed, seed_if_empty


def sign_in(client, email=DEMO_EMAIL):
    r = client.post("/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_seeded_demo_fills_every_dashboard_panel(client):
    with SessionLocal() as db:
        seed(db)
    h = sign_in(client)
    rid = client.get("/rubrics", headers=h).json()[0]["id"]
    stamper_id = client.get("/me", headers=sign_in(client, STAFF_EMAILS["scorer3"])).json()["id"]

    summary = client.get("/dashboard/summary", headers=h).json()
    assert summary["counts"]["tasks"] == 4 and summary["counts"]["responses"] == 41 and summary["counts"]["code_runs"] == 3
    assert summary["evaluations_by_status"] == {"done": 37, "failed": 1} and summary["code_runs_by_status"] == {"done": 3}

    cal = client.get(f"/rubrics/{rid}/calibration", headers=h).json()
    assert cal["n_pairs"] == 37 and 0 < cal["mae"] < 0.2 and cal["pearson"] > 0.6

    bench = client.get(f"/rubrics/{rid}/benchmark", headers=h).json()
    assert bench["n_items"] == 37 and bench["n_scorers"] == 4 and bench["judge_models"] == ["demo-judge (synthetic)"]
    assert 0.7 < bench["human_alpha"] < 0.95 and bench["metrics"]["mae"]["ci_low"] is not None

    rel = client.get(f"/rubrics/{rid}/reliability", headers=h).json()
    assert rel["n_scorers"] == 4 and [s["scorer_id"] for s in rel["scorers"] if s["flagged"]] == [stamper_id]
    fraud = client.get(f"/rubrics/{rid}/scorer-integrity", headers=h).json()
    assert [s["scorer_id"] for s in fraud["scorers"] if s["status"] == "flagged"] == [stamper_id]

    drift = client.get(f"/rubrics/{rid}/drift?window=10", headers=h).json()
    assert drift["status"] == "drift" and drift["score_drift"] is True

    usage = client.get("/stats/usage?days=30", headers=h).json()
    assert usage["n_calls"] == 42 and usage["n_ok"] == 37 and usage["by_model"][0]["model"] == "demo-judge (synthetic)"

    first_task = client.get("/tasks", headers=h).json()[0]
    integrity = client.get(f"/tasks/{first_task['id']}/integrity", headers=h).json()
    assert first_task["title"] == "Explain how DNS works" and len(integrity["duplicate_pairs"]) == 2
    assert [f["label"] for f in integrity["ai_flags"]] == ["likely"]


def test_seeding_twice_changes_nothing(client):
    assert seed_if_empty() is True
    assert seed_if_empty() is False
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Organization)) == 1

