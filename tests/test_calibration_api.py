import json

import pytest

from app.db import SessionLocal
from app.judge.fake import ScriptedJudgeClient
from app.judge.service import run_evaluation
from tests.conftest import PASSWORD, login, register

RUBRIC = {"name": "R", "criteria": [{"name": "Accuracy", "max_score": 10, "weight": 1}]}


def judge_out(score):
    return json.dumps({"criteria": [{"name": "Accuracy", "score": score, "rationale": "r"}]})


def setup(client, human, judge):
    h = register(client)
    task = client.post("/tasks", json={"title": "T", "prompt": "P"}, headers=h).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    for i, (hs, js) in enumerate(zip(human, judge)):
        resp = client.post(f"/tasks/{task['id']}/responses",
                           json={"author_type": "llm", "content": f"answer {i}"}, headers=h).json()
        r = client.post(f"/responses/{resp['id']}/human-scores",
                        json={"rubric_id": rubric["id"], "scores": [{"name": "Accuracy", "score": hs}]}, headers=h)
        assert r.status_code == 201, r.text
        ev = client.post("/evaluations", json={"response_id": resp["id"], "rubric_id": rubric["id"]}, headers=h).json()
        with SessionLocal() as db:
            run_evaluation(db, ev["id"], ScriptedJudgeClient([judge_out(js)]))
    return h, rubric


def test_calibration_metrics(client):
    h, rubric = setup(client, human=[2, 5, 9], judge=[3, 5, 8])
    c = client.get(f"/rubrics/{rubric['id']}/calibration", headers=h).json()
    assert c["n_pairs"] == 3
    assert c["mae"] == pytest.approx(0.0667, abs=1e-3)
    assert c["bias"] == pytest.approx(0.0, abs=1e-3)
    assert c["spearman"] == pytest.approx(1.0)
    assert c["pearson"] > 0.95
    assert c["within_0_1"] == 1.0
    assert c["weighted_kappa"] == pytest.approx(0.9464, abs=1e-3)
    assert c["per_criterion_kappa"]["Accuracy"] == pytest.approx(0.9464, abs=1e-3)
    assert c["per_criterion_mae"]["Accuracy"] == pytest.approx(0.0667, abs=1e-3)


def test_calibration_empty(client):
    h = register(client)
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    c = client.get(f"/rubrics/{rubric['id']}/calibration", headers=h).json()
    assert c["n_pairs"] == 0 and c["mae"] is None


def test_human_score_validation(client):
    h = register(client)
    task = client.post("/tasks", json={"title": "T", "prompt": "P"}, headers=h).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    resp = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "human", "content": "x"}, headers=h).json()
    url = f"/responses/{resp['id']}/human-scores"
    bad = client.post(url, json={"rubric_id": rubric["id"], "scores": [{"name": "Accuracy", "score": 99}]}, headers=h)
    assert bad.status_code == 422
    unknown = client.post(url, json={"rubric_id": rubric["id"], "scores": [{"name": "Nope", "score": 1}]}, headers=h)
    assert unknown.status_code == 422


def test_rescoring_replaces_previous_score(client):
    h = register(client)
    task = client.post("/tasks", json={"title": "T", "prompt": "P"}, headers=h).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    resp = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "human", "content": "x"}, headers=h).json()
    url = f"/responses/{resp['id']}/human-scores"
    for score in (3, 7):
        r = client.post(url, json={"rubric_id": rubric["id"], "scores": [{"name": "Accuracy", "score": score}]}, headers=h)
    assert r.json()["normalized_score"] == 0.7


def test_human_scores_tenant_and_role_checks(client):
    h, rubric = setup(client, human=[5], judge=[5])
    other = register(client, "Org B", "b@b.com")
    assert client.get(f"/rubrics/{rubric['id']}/calibration", headers=other).status_code == 404
    assert client.post("/responses/1/human-scores",
                       json={"rubric_id": rubric["id"], "scores": [{"name": "Accuracy", "score": 1}]},
                       headers=other).status_code == 404
    client.post("/users", json={"email": "v@acme.com", "password": PASSWORD, "role": "viewer"}, headers=h)
    viewer = login(client, "v@acme.com")
    assert client.post("/responses/1/human-scores",
                       json={"rubric_id": rubric["id"], "scores": [{"name": "Accuracy", "score": 1}]},
                       headers=viewer).status_code == 403
