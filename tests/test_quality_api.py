from datetime import datetime, timedelta, timezone

from app.db import SessionLocal
from app.models import Evaluation
from tests.conftest import PASSWORD, login, register

RUBRIC = {"name": "R", "criteria": [{"name": "Accuracy", "max_score": 10, "weight": 1}]}
BASE = [2, 4, 6, 8, 9, 3]


def _team(client):
    owner = register(client)
    heads = [owner]
    for i in (1, 2):
        r = client.post("/users", json={"email": f"s{i}@acme.com", "password": PASSWORD, "role": "staff"}, headers=owner)
        assert r.status_code == 201, r.text
        heads.append(login(client, f"s{i}@acme.com"))
    return heads


def _score(client, h, resp_id, rubric_id, value):
    r = client.post(
        f"/responses/{resp_id}/human-scores",
        json={"rubric_id": rubric_id, "scores": [{"name": "Accuracy", "score": value}]},
        headers=h,
    )
    assert r.status_code == 201, r.text


def _scored_rubric(client, heads, third):
    owner, s1, s2 = heads
    task = client.post("/tasks", json={"title": "T", "prompt": "P"}, headers=owner).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=owner).json()
    for i, base in enumerate(BASE):
        resp = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "human", "content": f"a{i}"},
                           headers=owner).json()
        _score(client, owner, resp["id"], rubric["id"], base)
        _score(client, s1, resp["id"], rubric["id"], base + (1 if i % 2 == 0 else -1))
        _score(client, s2, resp["id"], rubric["id"], third(i, base))
    return rubric


def test_reliability_flags_the_outlier_scorer(client):
    heads = _team(client)
    rubric = _scored_rubric(client, heads, lambda i, b: 10 - b)
    body = client.get(f"/rubrics/{rubric['id']}/reliability", headers=heads[0]).json()
    assert body["n_scorers"] == 3 and body["n_multi_scored"] == 6
    assert body["alpha"] < 0.667 and body["alpha_label"] == "unreliable"
    outlier_id = client.get("/me", headers=heads[2]).json()["id"]
    flagged = {s["scorer_id"]: s["flagged"] for s in body["scorers"]}
    assert flagged[outlier_id] is True and sum(flagged.values()) == 1
    assert body["alpha_per_criterion"]["Accuracy"] is not None


def test_reliability_is_high_for_consistent_scorers(client):
    heads = _team(client)
    rubric = _scored_rubric(client, heads, lambda i, b: b + (-1 if i % 2 == 0 else 1))
    body = client.get(f"/rubrics/{rubric['id']}/reliability", headers=heads[0]).json()
    assert body["alpha"] >= 0.8 and body["alpha_label"] == "reliable"
    assert not any(s["flagged"] for s in body["scorers"])


def test_reliability_with_two_scorers_explains_why_no_flags(client):
    owner = register(client)
    client.post("/users", json={"email": "s1@acme.com", "password": PASSWORD, "role": "staff"}, headers=owner)
    s1 = login(client, "s1@acme.com")
    task = client.post("/tasks", json={"title": "T", "prompt": "P"}, headers=owner).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=owner).json()
    for i, base in enumerate(BASE):
        resp = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "human", "content": f"a{i}"},
                           headers=owner).json()
        _score(client, owner, resp["id"], rubric["id"], base)
        _score(client, s1, resp["id"], rubric["id"], 10 - base)
    body = client.get(f"/rubrics/{rubric['id']}/reliability", headers=owner).json()
    assert body["note"] and not any(s["flagged"] for s in body["scorers"])


def test_reliability_empty_and_tenant_scoped(client):
    h = register(client)
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    body = client.get(f"/rubrics/{rubric['id']}/reliability", headers=h).json()
    assert body["n_scorers"] == 0 and body["alpha"] is None and body["alpha_label"] == "undefined"
    other = register(client, "Org B", "b@b.com")
    assert client.get(f"/rubrics/{rubric['id']}/reliability", headers=other).status_code == 404
    assert client.get(f"/rubrics/{rubric['id']}/drift", headers=other).status_code == 404


# ---------------------------------------------------------------- drift
def _seed_evaluations(client, rows):
    """rows: list of (status, normalized_score, judge_model) inserted in order."""
    h = register(client)
    org_id = client.get("/me", headers=h).json()["org_id"]
    task = client.post("/tasks", json={"title": "T", "prompt": "P"}, headers=h).json()
    resp = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "llm", "content": "x"}, headers=h).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with SessionLocal() as db:
        for i, (status, score, model) in enumerate(rows):
            db.add(Evaluation(
                org_id=org_id, response_id=resp["id"], rubric_id=rubric["id"], status=status,
                scores={"criteria": []} if status == "done" else None, normalized_score=score,
                judge_model=model, attempts=1, created_at=t0 + timedelta(minutes=i),
            ))
        db.commit()
    return h, rubric


def _done(scores, model="m1"):
    return [("done", s, model) for s in scores]


def test_drift_endpoint_flags_score_shift(client):
    h, rubric = _seed_evaluations(client, _done([0.45, 0.55] * 15) + _done([0.8] * 10))
    body = client.get(f"/rubrics/{rubric['id']}/drift?window=10", headers=h).json()
    assert body["status"] == "drift" and body["score_drift"] is True
    assert body["baseline_n"] == 30 and body["recent_n"] == 10 and body["shift"] > 0.25
    assert body["alerts"]


def test_drift_endpoint_stable(client):
    h, rubric = _seed_evaluations(client, _done([0.45, 0.55] * 20))
    body = client.get(f"/rubrics/{rubric['id']}/drift?window=10", headers=h).json()
    assert body["status"] == "stable" and body["alerts"] == []


def test_drift_endpoint_insufficient_data(client):
    h, rubric = _seed_evaluations(client, _done([0.5] * 8))
    body = client.get(f"/rubrics/{rubric['id']}/drift?window=5", headers=h).json()
    assert body["status"] == "insufficient_data"


def test_drift_detects_judge_model_change(client):
    h, rubric = _seed_evaluations(client, _done([0.45, 0.55] * 15, "m1") + _done([0.45, 0.55] * 5, "m2"))
    body = client.get(f"/rubrics/{rubric['id']}/drift?window=10", headers=h).json()
    assert body["judge_model_changed"] is True
    assert any("m2" in a for a in body["alerts"])


def test_drift_reports_rising_failure_rate(client):
    recent = _done([0.5] * 5) + [("failed", None, "m1")] * 5
    h, rubric = _seed_evaluations(client, _done([0.5] * 30) + recent)
    body = client.get(f"/rubrics/{rubric['id']}/drift?window=10", headers=h).json()
    assert body["recent_failure_rate"] == 0.5 and body["baseline_failure_rate"] == 0.0
    assert any("Failure rate" in a for a in body["alerts"])


def test_drift_window_is_validated(client):
    h, rubric = _seed_evaluations(client, _done([0.5] * 12))
    assert client.get(f"/rubrics/{rubric['id']}/drift?window=2", headers=h).status_code == 422
