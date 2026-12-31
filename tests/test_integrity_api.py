from tests.conftest import PASSWORD, login, register
from tests.test_integrity_logic import CODE_A, CODE_B, CODE_C, HUMAN, NEAR, OTHER, P

BOILER = "Certainly! Here is a revised explanation of how DNS works for your assignment."
RUBRIC2 = {"name": "R", "criteria": [{"name": "Accuracy", "max_score": 10, "weight": 1},
                                     {"name": "Clarity", "max_score": 10, "weight": 1}]}


def make_task(client, h, task_type="text"):
    return client.post("/tasks", json={"title": "T", "prompt": "P", "task_type": task_type}, headers=h).json()


def add(client, h, task_id, content, author_type="human", label=""):
    r = client.post(f"/tasks/{task_id}/responses",
                    json={"author_type": author_type, "author_label": label, "content": content}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def report(client, h, task_id, query=""):
    r = client.get(f"/tasks/{task_id}/integrity{query}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def pairs_of(body):
    return {(p["response_a"], p["response_b"]): p for p in body["duplicate_pairs"]}


def test_near_and_exact_duplicates_are_reported(client):
    h = register(client)
    t = make_task(client, h)
    a, b, c, d = (add(client, h, t["id"], x) for x in (P, NEAR, OTHER, P))
    pairs = pairs_of(report(client, h, t["id"]))
    assert pairs[(a, b)]["similarity"] > 0.9 and pairs[(a, b)]["exact"] is False
    assert pairs[(a, d)]["exact"] is True and pairs[(a, d)]["similarity"] == 1.0
    assert not any(c in key for key in pairs)


def test_two_llm_answers_are_not_a_duplicate_but_human_copying_a_model_is(client):
    h = register(client)
    t = make_task(client, h)
    x = add(client, h, t["id"], P, "llm", "model-a")
    y = add(client, h, t["id"], P, "llm", "model-a")
    z = add(client, h, t["id"], P, "human", "alice")
    pairs = pairs_of(report(client, h, t["id"]))
    assert (x, y) not in pairs and (x, z) in pairs and (y, z) in pairs
    assert pairs[(x, z)]["author_a"] == "llm:model-a" and pairs[(x, z)]["author_b"] == "human:alice"


def test_ai_boilerplate_is_flagged_for_human_answers_only(client):
    h = register(client)
    t = make_task(client, h)
    flagged = add(client, h, t["id"], BOILER, "human", "cohort-a")
    add(client, h, t["id"], BOILER, "llm", "model-a")
    add(client, h, t["id"], HUMAN, "human", "cohort-b")
    body = report(client, h, t["id"])
    assert body["kind"] == "text" and body["n_ai_analyzed"] == 2
    assert [f["response_id"] for f in body["ai_flags"]] == [flagged]
    assert body["ai_flags"][0]["label"] == "likely" and body["ai_flags"][0]["signals"][0]["name"] == "llm_boilerplate"
    assert {g["group"] for g in body["fairness"]["groups"]} == {"cohort-a", "cohort-b"}
    assert body["fairness"]["note"] and any("never as proof" in n for n in body["notes"])


def test_code_tasks_use_code_normalization_and_skip_text_heuristics(client):
    h = register(client)
    t = make_task(client, h, "code")
    a, b, c = (add(client, h, t["id"], x) for x in (CODE_A, CODE_B, CODE_C))
    body = report(client, h, t["id"])
    pairs = pairs_of(body)
    assert body["kind"] == "code" and pairs[(a, b)]["exact"] is True and (a, c) not in pairs and (b, c) not in pairs
    assert body["n_ai_analyzed"] == 0 and body["ai_flags"] == [] and body["fairness"] is None


def test_threshold_changes_what_is_reported(client):
    h = register(client)
    t = make_task(client, h)
    add(client, h, t["id"], P)
    add(client, h, t["id"], NEAR)
    assert len(report(client, h, t["id"], "?threshold=0.8")["duplicate_pairs"]) == 1
    assert report(client, h, t["id"], "?threshold=1.0")["duplicate_pairs"] == []


def test_task_integrity_access_rules_and_validation(client):
    owner = register(client)
    client.post("/users", json={"email": "v@acme.com", "password": PASSWORD, "role": "viewer"}, headers=owner)
    viewer = login(client, "v@acme.com")
    t = make_task(client, owner)
    assert client.get(f"/tasks/{t['id']}/integrity", headers=viewer).status_code == 403
    other = register(client, "Org B", "b@b.com")
    assert client.get(f"/tasks/{t['id']}/integrity", headers=other).status_code == 404
    assert client.get(f"/tasks/{t['id']}/integrity?threshold=0.3", headers=owner).status_code == 422
    assert client.get(f"/tasks/{t['id']}/integrity?threshold=1.5", headers=owner).status_code == 422


# ---------------------------------------------------------------- scorer integrity
def _score(client, h, response_id, rubric_id, accuracy, clarity):
    r = client.post(f"/responses/{response_id}/human-scores",
                    json={"rubric_id": rubric_id, "scores": [{"name": "Accuracy", "score": accuracy},
                                                             {"name": "Clarity", "score": clarity}]}, headers=h)
    assert r.status_code == 201, r.text


def test_scorer_integrity_flags_rubber_stamping_only(client):
    owner = register(client)
    client.post("/users", json={"email": "s1@acme.com", "password": PASSWORD, "role": "staff"}, headers=owner)
    careful = login(client, "s1@acme.com")
    t = make_task(client, owner)
    rubric = client.post("/rubrics", json=RUBRIC2, headers=owner).json()
    for i in range(12):
        rid = add(client, owner, t["id"], f"answer {i}")
        _score(client, owner, rid, rubric["id"], 7, 7)  # rubber stamp
        _score(client, careful, rid, rubric["id"], i % 10, (i * 3 + 1) % 10)  # varied
    body = client.get(f"/rubrics/{rubric['id']}/scorer-integrity", headers=owner).json()
    by_id = {s["scorer_id"]: s for s in body["scorers"]}
    bad = by_id[client.get("/me", headers=owner).json()["id"]]
    good = by_id[client.get("/me", headers=careful).json()["id"]]
    bad_names = {s["name"] for s in bad["signals"]}
    good_names = {s["name"] for s in good["signals"]}
    assert bad["status"] == "flagged" and {"repeated_identical_scores", "straight_lining"} <= bad_names
    assert not ({"repeated_identical_scores", "straight_lining"} & good_names)
    assert bad["n"] == good["n"] == 12 and "not proof" in body["note"]


def test_scorer_integrity_access_rules(client):
    owner = register(client)
    client.post("/users", json={"email": "v@acme.com", "password": PASSWORD, "role": "viewer"}, headers=owner)
    viewer = login(client, "v@acme.com")
    rubric = client.post("/rubrics", json=RUBRIC2, headers=owner).json()
    assert client.get(f"/rubrics/{rubric['id']}/scorer-integrity", headers=viewer).status_code == 403
    other = register(client, "Org B", "b@b.com")
    assert client.get(f"/rubrics/{rubric['id']}/scorer-integrity", headers=other).status_code == 404
    empty = client.get(f"/rubrics/{rubric['id']}/scorer-integrity", headers=owner).json()
    assert empty["scorers"] == []
