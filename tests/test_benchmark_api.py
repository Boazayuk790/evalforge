import dataclasses
import json

import pytest

from app.config import settings
from app.db import SessionLocal
from app.judge.fake import ScriptedJudgeClient
from app.judge.service import run_evaluation
from app.routers import auth as auth_router
from tests.conftest import PASSWORD, login, register

RUBRIC = {"name": "Answer quality", "criteria": [{"name": "Accuracy", "max_score": 10, "weight": 2},
                                                 {"name": "Clarity", "max_score": 5, "weight": 1}]}


def make_task(client, h, title="T"):
    return client.post("/tasks", json={"title": title, "prompt": f"Prompt for {title}"}, headers=h).json()


def add_response(client, h, task_id, content, author_type="llm", label=""):
    r = client.post(f"/tasks/{task_id}/responses",
                    json={"author_type": author_type, "author_label": label, "content": content}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def human_score(client, h, response_id, rubric_id, accuracy, clarity):
    r = client.post(f"/responses/{response_id}/human-scores",
                    json={"rubric_id": rubric_id, "scores": [{"name": "Accuracy", "score": accuracy},
                                                             {"name": "Clarity", "score": clarity}]}, headers=h)
    assert r.status_code == 201, r.text


def judge(client, h, response_id, rubric_id, accuracy, clarity):
    ev = client.post("/evaluations", json={"response_id": response_id, "rubric_id": rubric_id}, headers=h).json()
    out = json.dumps({"criteria": [{"name": "Accuracy", "score": accuracy, "rationale": "r"},
                                   {"name": "Clarity", "score": clarity, "rationale": "r"}]})
    with SessionLocal() as db:
        run_evaluation(db, ev["id"], ScriptedJudgeClient([out]), sleep=lambda s: None)


# ------------------------------------------------------------------ label queue
def test_label_queue_is_blind_and_tracks_progress(client):
    h = register(client)
    task = make_task(client, h)
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    ids = [add_response(client, h, task["id"], f"answer {i}", "llm", "model-a") for i in range(3)]
    judge(client, h, ids[0], rubric["id"], 9, 5)  # the judge has already scored the first answer

    url = f"/rubrics/{rubric['id']}/label-queue"
    q = client.get(url, headers=h).json()
    assert q["progress"] == {"labeled": 0, "total": 3}
    assert q["item"]["response_id"] == ids[0] and q["item"]["content"] == "answer 0" and q["item"]["task_title"] == "T"
    assert set(q["item"]) == {"response_id", "task_id", "task_title", "task_prompt", "content"}  # no author, label or judge data
    assert [c["name"] for c in q["criteria"]] == ["Accuracy", "Clarity"]

    human_score(client, h, ids[0], rubric["id"], 7, 4)
    q = client.get(url, headers=h).json()
    assert q["item"]["response_id"] == ids[1] and q["progress"] == {"labeled": 1, "total": 3}
    human_score(client, h, ids[1], rubric["id"], 5, 3)
    human_score(client, h, ids[2], rubric["id"], 2, 1)
    done = client.get(url, headers=h).json()
    assert done["item"] is None and done["progress"] == {"labeled": 3, "total": 3}


def test_label_queue_is_per_user_and_can_be_filtered_by_task(client):
    owner = register(client)
    client.post("/users", json={"email": "s1@acme.com", "password": PASSWORD, "role": "staff"}, headers=owner)
    staff = login(client, "s1@acme.com")
    t1, t2 = make_task(client, owner, "One"), make_task(client, owner, "Two")
    rubric = client.post("/rubrics", json=RUBRIC, headers=owner).json()
    a = add_response(client, owner, t1["id"], "a")
    add_response(client, owner, t1["id"], "b")
    c = add_response(client, owner, t2["id"], "c")
    human_score(client, owner, a, rubric["id"], 5, 3)
    url = f"/rubrics/{rubric['id']}/label-queue"
    assert client.get(url, headers=owner).json()["progress"] == {"labeled": 1, "total": 3}
    assert client.get(url, headers=staff).json()["progress"] == {"labeled": 0, "total": 3}  # everyone labels independently
    only_two = client.get(f"{url}?task_id={t2['id']}", headers=owner).json()
    assert only_two["progress"] == {"labeled": 0, "total": 1} and only_two["item"]["response_id"] == c


def test_label_queue_access_rules(client):
    owner = register(client)
    client.post("/users", json={"email": "v@acme.com", "password": PASSWORD, "role": "viewer"}, headers=owner)
    viewer = login(client, "v@acme.com")
    task = make_task(client, owner)
    rubric = client.post("/rubrics", json=RUBRIC, headers=owner).json()
    url = f"/rubrics/{rubric['id']}/label-queue"
    assert client.get(url, headers=viewer).status_code == 403
    other = register(client, "Org B", "b@b.com")
    assert client.get(url, headers=other).status_code == 404
    mine = client.post("/rubrics", json=RUBRIC, headers=other).json()
    assert client.get(f"/rubrics/{mine['id']}/label-queue?task_id={task['id']}", headers=other).status_code == 404


# ------------------------------------------------------------------ benchmark report
def build_benchmark(client, n=8):
    h = register(client)
    task = make_task(client, h)
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    for i in range(n):
        rid = add_response(client, h, task["id"], f"answer number {i} about dns")
        human_score(client, h, rid, rubric["id"], i + 1, 3)
        judge(client, h, rid, rubric["id"], min(10, i + 2), 3)  # the judge is exactly one accuracy point too generous
    return h, rubric


def test_benchmark_report_has_estimates_intervals_and_honest_caveats(client):
    h, rubric = build_benchmark(client)
    body = client.get(f"/rubrics/{rubric['id']}/benchmark", headers=h).json()
    assert body["n_items"] == 8 and body["n_scorers"] == 1 and body["judge_models"] == ["scripted"]
    mae, bias = body["metrics"]["mae"], body["metrics"]["bias"]
    assert mae["estimate"] == pytest.approx(0.0667, abs=1e-3) and bias["estimate"] == pytest.approx(0.0667, abs=1e-3)
    assert mae["ci_low"] <= mae["estimate"] <= mae["ci_high"]
    assert body["metrics"]["pearson"]["estimate"] > 0.95 and body["human_alpha"] is None
    assert body["bands"] and 1 <= len(body["worst_cases"]) <= 5
    assert body["worst_cases"][0]["excerpt"].startswith("answer number")
    caveats = " ".join(body["caveats"])
    assert "Very small sample" in caveats and "single scorer" in caveats
    assert "bootstrap" in body["method"]


def test_benchmark_markdown_is_ready_to_publish(client):
    h, rubric = build_benchmark(client)
    r = client.get(f"/rubrics/{rubric['id']}/benchmark.md", headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    for needle in ("# Judge benchmark: Answer quality", "| Metric | Estimate | 95% CI |", "## Caveats", "## Method", "scripted"):
        assert needle in r.text


def test_benchmark_with_no_data_and_access_rules(client):
    h = register(client)
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    body = client.get(f"/rubrics/{rubric['id']}/benchmark", headers=h).json()
    assert body["n_items"] == 0 and body["metrics"]["mae"]["estimate"] is None and "No items" in body["caveats"][0]
    other = register(client, "Org B", "b@b.com")
    assert client.get(f"/rubrics/{rubric['id']}/benchmark", headers=other).status_code == 404
    assert client.get(f"/rubrics/{rubric['id']}/benchmark.md", headers=other).status_code == 404
    assert client.get(f"/rubrics/{rubric['id']}/benchmark").status_code == 401


# ------------------------------------------------------------------ public-demo switch
def test_registration_can_be_disabled_for_a_public_demo(client, monkeypatch):
    register(client, "Acme Corp", "owner@acme.com")
    monkeypatch.setattr(auth_router, "settings", dataclasses.replace(settings, allow_registration=False))
    r = client.post("/auth/register", json={"org_name": "Other Org", "email": "x@other.com", "password": PASSWORD})
    assert r.status_code == 403 and "disabled" in r.json()["detail"]
    assert client.post("/auth/login", json={"email": "owner@acme.com", "password": PASSWORD}).status_code == 200
