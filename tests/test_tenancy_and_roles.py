from app.db import SessionLocal
from app.models import AuditLog
from tests.conftest import PASSWORD, login, register

RUBRIC = {"name": "Quality", "criteria": [{"name": "Accuracy", "max_score": 10, "weight": 2}]}
TASK = {"title": "Explain DNS", "prompt": "Explain how DNS works.", "task_type": "text"}


def _setup_org(client, org, email):
    h = register(client, org, email)
    task = client.post("/tasks", json=TASK, headers=h).json()
    resp = client.post(
        f"/tasks/{task['id']}/responses",
        json={"author_type": "llm", "author_label": "model-a", "content": "DNS maps names to IPs."},
        headers=h,
    ).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    return h, task, resp, rubric


def test_org_cannot_read_other_orgs_data(client):
    ha, task, resp, rubric = _setup_org(client, "Org A", "a@a.com")
    hb = register(client, "Org B", "b@b.com")
    assert client.get(f"/tasks/{task['id']}", headers=hb).status_code == 404
    assert client.get(f"/rubrics/{rubric['id']}", headers=hb).status_code == 404
    assert client.get(f"/tasks/{task['id']}/responses", headers=hb).status_code == 404
    assert client.get("/tasks", headers=hb).json() == []
    assert client.get("/rubrics", headers=hb).json() == []


def test_org_cannot_evaluate_other_orgs_response(client):
    _, _, resp, rubric = _setup_org(client, "Org A", "a@a.com")
    hb, _, _, rubric_b = _setup_org(client, "Org B", "b@b.com")
    r = client.post("/evaluations", json={"response_id": resp["id"], "rubric_id": rubric_b["id"]}, headers=hb)
    assert r.status_code == 404
    r = client.post("/evaluations", json={"response_id": resp["id"], "rubric_id": rubric["id"]}, headers=hb)
    assert r.status_code == 404


def test_viewer_is_read_only(client):
    owner = register(client)
    r = client.post(
        "/users", json={"email": "view@acme.com", "password": PASSWORD, "role": "viewer"}, headers=owner
    )
    assert r.status_code == 201
    viewer = login(client, "view@acme.com")
    assert client.post("/tasks", json=TASK, headers=viewer).status_code == 403
    assert client.post("/rubrics", json=RUBRIC, headers=viewer).status_code == 403
    assert client.get("/tasks", headers=viewer).status_code == 200


def test_only_owner_can_create_users(client):
    owner = register(client)
    client.post("/users", json={"email": "m@acme.com", "password": PASSWORD, "role": "manager"}, headers=owner)
    manager = login(client, "m@acme.com")
    r = client.post("/users", json={"email": "x@acme.com", "password": PASSWORD, "role": "staff"}, headers=manager)
    assert r.status_code == 403


def test_new_user_joins_owners_org(client):
    owner = register(client)
    task = client.post("/tasks", json=TASK, headers=owner).json()
    client.post("/users", json={"email": "s@acme.com", "password": PASSWORD, "role": "staff"}, headers=owner)
    staff = login(client, "s@acme.com")
    assert client.get(f"/tasks/{task['id']}", headers=staff).status_code == 200


def test_audit_log_written(client):
    _setup_org(client, "Org A", "a@a.com")
    with SessionLocal() as db:
        actions = {(a.action, a.entity) for a in db.query(AuditLog).all()}
    assert ("register", "organization") in actions
    assert ("create", "task") in actions
    assert ("create", "response") in actions
