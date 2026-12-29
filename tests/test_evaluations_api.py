import json

from app import dispatch
from app.db import SessionLocal
from app.judge.fake import ScriptedJudgeClient
from app.judge.service import run_evaluation
from tests.conftest import PASSWORD, login, register
from tests.test_judge_service import GOOD, make_eval


def test_create_enqueues_evaluation(client, monkeypatch):
    calls = []
    monkeypatch.setattr(dispatch, "enqueue_evaluation", lambda i: calls.append(i))
    _, ev_id = make_eval(client)
    assert calls == [ev_id]


def test_queue_failure_does_not_break_request(client, monkeypatch):
    def boom(_):
        raise RuntimeError("redis down")

    monkeypatch.setattr(dispatch, "enqueue_evaluation", boom)
    h, ev_id = make_eval(client)
    assert client.get(f"/evaluations/{ev_id}", headers=h).json()["status"] == "pending"


def test_retry_only_for_failed_and_reenqueues(client, monkeypatch):
    h, ev_id = make_eval(client)
    assert client.post(f"/evaluations/{ev_id}/retry", headers=h).status_code == 409  # still pending
    with SessionLocal() as db:
        run_evaluation(db, ev_id, ScriptedJudgeClient(["x", "x", "x"]), sleep=lambda s: None)
    assert client.get(f"/evaluations/{ev_id}", headers=h).json()["status"] == "failed"
    calls = []
    monkeypatch.setattr(dispatch, "enqueue_evaluation", lambda i: calls.append(i))
    r = client.post(f"/evaluations/{ev_id}/retry", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "pending" and r.json()["error"] is None
    assert calls == [ev_id]


def test_done_evaluation_exposes_scores_via_api(client):
    h, ev_id = make_eval(client)
    with SessionLocal() as db:
        run_evaluation(db, ev_id, ScriptedJudgeClient([GOOD]))
    body = client.get(f"/evaluations/{ev_id}", headers=h).json()
    assert body["status"] == "done" and body["normalized_score"] == 0.8 and body["attempts"] == 1


def test_retry_is_tenant_scoped_and_role_checked(client):
    h, ev_id = make_eval(client)
    other = register(client, "Org B", "b@b.com")
    assert client.post(f"/evaluations/{ev_id}/retry", headers=other).status_code == 404
    client.post("/users", json={"email": "v@acme.com", "password": PASSWORD, "role": "viewer"}, headers=h)
    viewer = login(client, "v@acme.com")
    assert client.post(f"/evaluations/{ev_id}/retry", headers=viewer).status_code == 403
