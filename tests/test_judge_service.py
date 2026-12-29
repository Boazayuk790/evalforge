import json

from app.db import SessionLocal
from app.judge.client import JudgeClientError
from app.judge.fake import HeuristicJudgeClient, ScriptedJudgeClient
from app.judge.service import run_evaluation
from app.models import Evaluation
from tests.conftest import register

RUBRIC = {"name": "R", "criteria": [
    {"name": "Accuracy", "max_score": 10, "weight": 2}, {"name": "Clarity", "max_score": 5, "weight": 1}]}
GOOD = json.dumps({"criteria": [
    {"name": "Accuracy", "score": 8, "rationale": "solid"}, {"name": "Clarity", "score": 4, "rationale": "clear"}]})
NO_WAIT = lambda s: None  # noqa: E731


def make_eval(client):
    h = register(client)
    task = client.post("/tasks", json={"title": "T", "prompt": "Explain DNS"}, headers=h).json()
    resp = client.post(f"/tasks/{task['id']}/responses",
                       json={"author_type": "llm", "content": "DNS maps names to IPs."}, headers=h).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    ev = client.post("/evaluations", json={"response_id": resp["id"], "rubric_id": rubric["id"]}, headers=h).json()
    return h, ev["id"]


def run(ev_id, fake, **kw):
    with SessionLocal() as db:
        return run_evaluation(db, ev_id, fake, sleep=NO_WAIT, **kw)


def test_success_first_try(client):
    _, ev_id = make_eval(client)
    fake = ScriptedJudgeClient([GOOD])
    ev = run(ev_id, fake)
    assert ev.status == "done" and ev.attempts == 1 and ev.error is None
    assert ev.normalized_score == 0.8 and ev.judge_model == "scripted"
    assert ev.scores["criteria"][0]["name"] == "Accuracy"


def test_retries_bad_json_then_succeeds_with_feedback(client):
    _, ev_id = make_eval(client)
    fake = ScriptedJudgeClient(["garbage", GOOD])
    ev = run(ev_id, fake)
    assert ev.status == "done" and ev.attempts == 2
    assert "previous output was invalid" in fake.prompts[1]


def test_fails_after_max_attempts_on_invalid_output(client):
    _, ev_id = make_eval(client)
    ev = run(ev_id, ScriptedJudgeClient(["bad", "bad", "bad"]), max_attempts=3)
    assert ev.status == "failed" and ev.attempts == 3 and "Invalid judge output" in ev.error


def test_provider_errors_are_retried_then_recorded(client):
    _, ev_id = make_eval(client)
    err = JudgeClientError("Gemini returned HTTP 429")
    ev = run(ev_id, ScriptedJudgeClient([err, GOOD]))
    assert ev.status == "done" and ev.attempts == 2


def test_provider_down_marks_failed(client):
    _, ev_id = make_eval(client)
    err = JudgeClientError("Network error: ConnectError")
    ev = run(ev_id, ScriptedJudgeClient([err, err, err]))
    assert ev.status == "failed" and "Judge call failed" in ev.error


def test_not_run_twice(client):
    _, ev_id = make_eval(client)
    fake = ScriptedJudgeClient([GOOD, GOOD])
    run(ev_id, fake)
    again = run(ev_id, fake)
    assert fake.calls == 1 and again.status == "done"


def test_running_evaluation_is_not_claimed_again(client):
    _, ev_id = make_eval(client)
    with SessionLocal() as db:
        db.get(Evaluation, ev_id).status = "running"
        db.commit()
    fake = ScriptedJudgeClient([GOOD])
    assert run(ev_id, fake).status == "running" and fake.calls == 0


def test_unexpected_bug_marks_failed_and_raises(client):
    import pytest

    _, ev_id = make_eval(client)
    with pytest.raises(ValueError):
        run(ev_id, ScriptedJudgeClient([ValueError("boom")]))
    with SessionLocal() as db:
        assert db.get(Evaluation, ev_id).status == "failed"


def test_heuristic_demo_judge_produces_valid_scores(client):
    _, ev_id = make_eval(client)
    ev = run(ev_id, HeuristicJudgeClient())
    assert ev.status == "done" and ev.normalized_score == 0.7
