import json

from app import dispatch
from app.db import SessionLocal
from app.sandbox.docker_sandbox import SandboxResult
from app.sandbox.service import run_code_run
from tests.conftest import PASSWORD, login, register

SECRET = "SECRET-EXPECTED-OUTPUT"


def code_task(client, h, task_type="code"):
    return client.post("/tasks", json={"title": "T", "prompt": "P", "task_type": task_type}, headers=h).json()


def add_case(client, h, task_id, stdin="1", expected=SECRET, name="c"):
    return client.post(f"/tasks/{task_id}/test-cases",
                       json={"name": name, "stdin": stdin, "expected_stdout": expected}, headers=h)


def submit(client, h, task_id, content="print(1)"):
    return client.post(f"/tasks/{task_id}/responses", json={"author_type": "human", "content": content},
                       headers=h).json()


def test_test_cases_crud_and_listing(client):
    h = register(client)
    task = code_task(client, h)
    a = add_case(client, h, task["id"], name="a")
    assert a.status_code == 201
    add_case(client, h, task["id"], name="b")
    listed = client.get(f"/tasks/{task['id']}/test-cases", headers=h).json()
    assert [c["name"] for c in listed] == ["a", "b"] and listed[0]["expected_stdout"] == SECRET
    assert client.delete(f"/test-cases/{a.json()['id']}", headers=h).status_code == 200
    assert len(client.get(f"/tasks/{task['id']}/test-cases", headers=h).json()) == 1


def test_test_cases_only_for_code_tasks_and_validated(client):
    h = register(client)
    text_task = code_task(client, h, "text")
    assert add_case(client, h, text_task["id"]).status_code == 409
    task = code_task(client, h)
    too_big = client.post(f"/tasks/{task['id']}/test-cases",
                          json={"stdin": "x" * 10_001, "expected_stdout": "y"}, headers=h)
    assert too_big.status_code == 422


def test_max_test_cases_per_task(client):
    h = register(client)
    task = code_task(client, h)
    for i in range(50):
        assert add_case(client, h, task["id"], name=str(i)).status_code == 201
    assert add_case(client, h, task["id"]).status_code == 409


def test_hidden_tests_are_not_readable_by_viewers_but_results_are(client):
    owner = register(client)
    client.post("/users", json={"email": "v@acme.com", "password": PASSWORD, "role": "viewer"}, headers=owner)
    viewer = login(client, "v@acme.com")
    task = code_task(client, owner)
    add_case(client, owner, task["id"])
    resp = submit(client, owner, task["id"])
    assert client.get(f"/tasks/{task['id']}/test-cases", headers=viewer).status_code == 403
    assert add_case(client, viewer, task["id"]).status_code == 403
    assert client.post(f"/responses/{resp['id']}/code-runs", headers=viewer).status_code == 403
    run = client.post(f"/responses/{resp['id']}/code-runs", headers=owner).json()
    with SessionLocal() as db:
        run_code_run(db, run["id"], runner=lambda c, s, l: SandboxResult("ok", stdout="nope\n"),
                     ready=lambda image: (True, ""))
    body = client.get(f"/code-runs/{run['id']}", headers=viewer).json()
    assert body["status"] == "done" and body["passed"] == 0 and body["total"] == 1
    assert SECRET not in json.dumps(body)  # results never reveal the hidden expected output


def test_code_run_preconditions(client):
    h = register(client)
    task = code_task(client, h)
    resp = submit(client, h, task["id"])
    assert client.post(f"/responses/{resp['id']}/code-runs", headers=h).status_code == 409  # no test cases
    text_resp = submit(client, h, code_task(client, h, "text")["id"])
    assert client.post(f"/responses/{text_resp['id']}/code-runs", headers=h).status_code == 409


def test_creating_a_run_enqueues_it_and_queue_failure_is_survivable(client, monkeypatch):
    h = register(client)
    task = code_task(client, h)
    add_case(client, h, task["id"])
    resp = submit(client, h, task["id"])
    calls = []
    monkeypatch.setattr(dispatch, "enqueue_code_run", lambda i: calls.append(i))
    run = client.post(f"/responses/{resp['id']}/code-runs", headers=h).json()
    assert calls == [run["id"]] and run["status"] == "pending"

    def boom(_):
        raise RuntimeError("redis down")

    monkeypatch.setattr(dispatch, "enqueue_code_run", boom)
    again = client.post(f"/responses/{resp['id']}/code-runs", headers=h)
    assert again.status_code == 201 and again.json()["status"] == "pending"
    assert len(client.get(f"/responses/{resp['id']}/code-runs", headers=h).json()) == 2


def test_code_endpoints_are_tenant_scoped(client):
    h = register(client)
    task = code_task(client, h)
    case = add_case(client, h, task["id"]).json()
    resp = submit(client, h, task["id"])
    run = client.post(f"/responses/{resp['id']}/code-runs", headers=h).json()
    other = register(client, "Org B", "b@b.com")
    assert client.get(f"/tasks/{task['id']}/test-cases", headers=other).status_code == 404
    assert add_case(client, other, task["id"]).status_code == 404
    assert client.delete(f"/test-cases/{case['id']}", headers=other).status_code == 404
    assert client.post(f"/responses/{resp['id']}/code-runs", headers=other).status_code == 404
    assert client.get(f"/code-runs/{run['id']}", headers=other).status_code == 404
    assert client.get(f"/responses/{resp['id']}/code-runs", headers=other).status_code == 404
