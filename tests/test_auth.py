from tests.conftest import PASSWORD, login, register


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_register_and_me(client):
    h = register(client)
    me = client.get("/me", headers=h).json()
    assert me["role"] == "owner" and me["email"] == "owner@acme.com"


def test_register_rejects_weak_password_and_bad_email(client):
    r = client.post("/auth/register", json={"org_name": "X1", "email": "a@b.co", "password": "short"})
    assert r.status_code == 422
    r = client.post("/auth/register", json={"org_name": "X1", "email": "nope", "password": PASSWORD})
    assert r.status_code == 422


def test_duplicate_email_conflict(client):
    register(client)
    r = client.post("/auth/register", json={"org_name": "Other", "email": "OWNER@acme.com", "password": PASSWORD})
    assert r.status_code == 409


def test_login_wrong_password(client):
    register(client)
    r = client.post("/auth/login", json={"email": "owner@acme.com", "password": "wrong-password-1"})
    assert r.status_code == 401


def test_login_unknown_user(client):
    r = client.post("/auth/login", json={"email": "ghost@acme.com", "password": PASSWORD})
    assert r.status_code == 401


def test_requires_token(client):
    assert client.get("/tasks").status_code == 401
    assert client.get("/tasks", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_login_returns_working_token(client):
    register(client)
    h = login(client, "owner@acme.com")
    assert client.get("/me", headers=h).status_code == 200
