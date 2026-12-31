from app import dispatch  # noqa: F401
from app.db import SessionLocal
from app.judge.fake import ScriptedJudgeClient
from app.judge.service import run_evaluation
from app.models import CodeRun
from app.sandbox.docker_sandbox import SandboxLimits, SandboxResult
from app.sandbox.service import latest_test_summary, run_code_run
from tests.conftest import register

READY = lambda image: (True, "")  # noqa: E731
NOT_READY = lambda image: (False, "Docker is not running. Start Docker Desktop.")  # noqa: E731
CASES = [("1 2", "3"), ("5 5", "10"), ("0 0", "0")]


def adder(code, stdin, limits):  # stands in for a correct submission
    return SandboxResult("ok", stdout=str(sum(map(int, stdin.split()))) + "\n", exit_code=0, runtime_ms=5)


def make_run(client, content="print(sum(map(int,input().split())))", cases=CASES):
    h = register(client)
    task = client.post("/tasks", json={"title": "Sum", "prompt": "Add two numbers", "task_type": "code"}, headers=h).json()
    for i, (stdin, expected) in enumerate(cases):
        r = client.post(f"/tasks/{task['id']}/test-cases",
                        json={"name": f"t{i}", "stdin": stdin, "expected_stdout": expected}, headers=h)
        assert r.status_code == 201, r.text
    resp = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "human", "content": content},
                       headers=h).json()
    run = client.post(f"/responses/{resp['id']}/code-runs", headers=h)
    assert run.status_code == 201, run.text
    return h, task, resp, run.json()["id"]


def go(run_id, runner=adder, ready=READY, limits=None):
    with SessionLocal() as db:
        return run_code_run(db, run_id, runner=runner, ready=ready, limits=limits)


def test_all_tests_pass(client):
    _, _, _, run_id = make_run(client)
    run = go(run_id)
    assert run.status == "done" and (run.passed, run.total, run.score) == (3, 3, 1.0)
    assert [r["status"] for r in run.results] == ["passed"] * 3 and run.results[0]["name"] == "t0"


def test_partial_pass_and_failure_modes(client):
    _, _, _, run_id = make_run(client)

    def flaky(code, stdin, limits):
        if stdin == "5 5":
            return SandboxResult("timeout", runtime_ms=10_000)
        if stdin == "0 0":
            return SandboxResult("ok", stdout="1\n", exit_code=0)
        return adder(code, stdin, limits)

    run = go(run_id, runner=flaky)
    assert run.status == "done" and run.passed == 1 and run.total == 3 and run.score == round(1 / 3, 4)
    assert [r["status"] for r in run.results] == ["passed", "timeout", "wrong_output"]


def test_sandbox_not_ready_fails_with_actionable_message(client):
    _, _, _, run_id = make_run(client)
    run = go(run_id, ready=NOT_READY)
    assert run.status == "failed" and "Start Docker Desktop" in run.error and run.passed is None


def test_sandbox_error_mid_run_fails_the_run(client):
    _, _, _, run_id = make_run(client)
    run = go(run_id, runner=lambda c, s, l: SandboxResult("sandbox_error", stderr="docker: daemon went away"))
    assert run.status == "failed" and "Sandbox error" in run.error


def test_oversized_submission_fails_without_running(client):
    _, _, _, run_id = make_run(client, content="x = 1\n" * 50)
    calls = []
    run = go(run_id, runner=lambda c, s, l: calls.append(1), limits=SandboxLimits(max_code_chars=100))
    assert run.status == "failed" and "longer than" in run.error and calls == []


def test_run_is_claimed_only_once(client):
    _, _, _, run_id = make_run(client)
    calls = []

    def counting(code, stdin, limits):
        calls.append(1)
        return adder(code, stdin, limits)

    go(run_id, runner=counting)
    again = go(run_id, runner=counting)
    assert len(calls) == 3 and again.status == "done"


def test_running_status_is_not_claimed(client):
    _, _, _, run_id = make_run(client)
    with SessionLocal() as db:
        db.get(CodeRun, run_id).status = "running"
        db.commit()
    calls = []
    run = go(run_id, runner=lambda c, s, l: calls.append(1))
    assert run.status == "running" and calls == []


def test_runner_bug_marks_failed_and_raises(client):
    import pytest

    _, _, _, run_id = make_run(client)

    def broken(code, stdin, limits):
        raise ValueError("boom")

    with pytest.raises(ValueError):
        go(run_id, runner=broken)
    with SessionLocal() as db:
        assert db.get(CodeRun, run_id).status == "failed"


def test_summary_feeds_the_judge_prompt(client):
    h, task, resp, run_id = make_run(client)
    with SessionLocal() as db:
        assert latest_test_summary(db, resp["id"]) is None  # nothing finished yet

    def two_of_three(code, stdin, limits):
        return SandboxResult("ok", stdout="999\n") if stdin == "0 0" else adder(code, stdin, limits)

    go(run_id, runner=two_of_three)
    with SessionLocal() as db:
        assert latest_test_summary(db, resp["id"]) == "2 of 3 hidden tests passed (failures: 1 wrong_output)"

    rubric = client.post("/rubrics", json={"name": "R", "criteria": [{"name": "Correctness", "max_score": 10}]},
                         headers=h).json()
    ev = client.post("/evaluations", json={"response_id": resp["id"], "rubric_id": rubric["id"]}, headers=h).json()
    good = '{"criteria": [{"name": "Correctness", "score": 6, "rationale": "2 of 3 pass"}]}'
    fake = ScriptedJudgeClient([good])
    with SessionLocal() as db:
        run_evaluation(db, ev["id"], fake, sleep=lambda s: None)
    assert "<test_results>\n2 of 3 hidden tests passed (failures: 1 wrong_output)\n</test_results>" in fake.prompts[0]
