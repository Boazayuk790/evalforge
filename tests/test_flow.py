from tests.conftest import register


def test_full_phase1_flow(client):
    h = register(client)
    rubric = client.post(
        "/rubrics",
        json={"name": "Code quality", "criteria": [
            {"name": "Correctness", "max_score": 10, "weight": 3},
            {"name": "Clarity", "max_score": 5},
        ]},
        headers=h,
    ).json()
    task = client.post("/tasks", json={"title": "FizzBuzz", "prompt": "Write FizzBuzz", "task_type": "code"}, headers=h).json()
    resp = client.post(
        f"/tasks/{task['id']}/responses",
        json={"author_type": "human", "content": "print('fizz')"},
        headers=h,
    ).json()
    ev = client.post("/evaluations", json={"response_id": resp["id"], "rubric_id": rubric["id"]}, headers=h)
    assert ev.status_code == 201
    assert ev.json()["status"] == "pending" and ev.json()["scores"] is None
    assert client.get(f"/evaluations/{ev.json()['id']}", headers=h).json()["id"] == ev.json()["id"]
    assert len(client.get("/evaluations", headers=h).json()) == 1


def test_rubric_validation(client):
    h = register(client)
    assert client.post("/rubrics", json={"name": "Empty", "criteria": []}, headers=h).status_code == 422
    bad = {"name": "Bad", "criteria": [{"name": "X", "max_score": 0}]}
    assert client.post("/rubrics", json=bad, headers=h).status_code == 422


def test_response_validation(client):
    h = register(client)
    task = client.post("/tasks", json={"title": "T", "prompt": "P"}, headers=h).json()
    r = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "robot", "content": "x"}, headers=h)
    assert r.status_code == 422
    r = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "llm", "content": ""}, headers=h)
    assert r.status_code == 422
