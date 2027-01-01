import pytest

from app import usage
from app.db import SessionLocal
from app.judge.fake import ScriptedJudgeClient
from app.judge.service import run_evaluation
from tests.conftest import register

GOOD = '{"criteria": [{"name": "Accuracy", "score": 8, "rationale": "solid"}]}'
RUBRIC = {"name": "R", "criteria": [{"name": "Accuracy", "max_score": 10, "weight": 1}]}
USAGES = [{"prompt_tokens": 100, "completion_tokens": 20}, {"prompt_tokens": 120, "completion_tokens": 30}]


def run_traced_evaluation(client, h=None, outputs=("not json", GOOD), usages=USAGES):
    h = h or register(client)
    task = client.post("/tasks", json={"title": "T", "prompt": "Explain DNS"}, headers=h).json()
    resp = client.post(f"/tasks/{task['id']}/responses", json={"author_type": "llm", "content": "DNS maps names."},
                       headers=h).json()
    rubric = client.post("/rubrics", json=RUBRIC, headers=h).json()
    ev = client.post("/evaluations", json={"response_id": resp["id"], "rubric_id": rubric["id"]}, headers=h).json()
    with SessionLocal() as db:
        run_evaluation(db, ev["id"], ScriptedJudgeClient(list(outputs), usages=list(usages)), sleep=lambda s: None)
    return h, ev["id"]


def test_every_judge_attempt_is_traced(client):
    h, ev_id = run_traced_evaluation(client)
    calls = client.get(f"/evaluations/{ev_id}/trace", headers=h).json()
    assert [(c["attempt"], c["status"]) for c in calls] == [(1, "invalid_output"), (2, "ok")]
    assert [c["prompt_tokens"] for c in calls] == [100, 120] and [c["completion_tokens"] for c in calls] == [20, 30]
    assert all(c["model"] == "scripted" and c["latency_ms"] >= 0 and c["cost_usd"] is None for c in calls)
    assert calls[0]["error"] and calls[1]["error"] is None


def test_provider_errors_are_traced_too(client):
    from app.judge.client import JudgeClientError

    h, ev_id = run_traced_evaluation(client, outputs=(JudgeClientError("Gemini returned HTTP 429"), GOOD), usages=())
    calls = client.get(f"/evaluations/{ev_id}/trace", headers=h).json()
    assert [c["status"] for c in calls] == ["error", "ok"] and "429" in calls[0]["error"]
    assert calls[0]["prompt_tokens"] is None  # unknown stays unknown


def test_usage_endpoint_aggregates_calls(client):
    h, _ = run_traced_evaluation(client)
    body = client.get("/stats/usage?days=7", headers=h).json()
    assert (body["n_calls"], body["n_ok"], body["success_rate"]) == (2, 1, 0.5)
    assert (body["prompt_tokens"], body["completion_tokens"]) == (220, 50)
    assert body["total_cost_usd"] is None and "JUDGE_PRICE" in body["cost_note"]
    assert body["by_model"][0]["model"] == "scripted" and len(body["daily"]) == 1 and body["daily"][0]["calls"] == 2


def test_cost_is_estimated_when_prices_are_configured(client, monkeypatch):
    monkeypatch.setattr(usage, "current_prices", lambda: (1.0, 2.0))
    h, ev_id = run_traced_evaluation(client)
    calls = client.get(f"/evaluations/{ev_id}/trace", headers=h).json()
    assert calls[0]["cost_usd"] == pytest.approx(0.00014) and calls[1]["cost_usd"] == pytest.approx(0.00018)
    assert client.get("/stats/usage", headers=h).json()["total_cost_usd"] == pytest.approx(0.00032)


def test_usage_and_trace_are_tenant_scoped_and_validated(client):
    h, ev_id = run_traced_evaluation(client)
    other = register(client, "Org B", "b@b.com")
    assert client.get("/stats/usage", headers=other).json()["n_calls"] == 0
    assert client.get(f"/evaluations/{ev_id}/trace", headers=other).status_code == 404
    assert client.get("/stats/usage?days=0", headers=h).status_code == 422
    assert client.get("/stats/usage?days=1000", headers=h).status_code == 422
    assert client.get("/stats/usage").status_code == 401


def test_dashboard_summary(client):
    h, _ = run_traced_evaluation(client)
    body = client.get("/dashboard/summary", headers=h).json()
    assert body["counts"] == {"tasks": 1, "responses": 1, "rubrics": 1, "human_scores": 0, "evaluations": 1, "code_runs": 0}
    assert body["evaluations_by_status"] == {"done": 1} and body["code_runs_by_status"] == {}
    assert body["mean_normalized_score"] == 0.8
    assert [e["status"] for e in body["recent_evaluations"]] == ["done"] and body["recent_evaluations"][0]["attempts"] == 2
    assert client.get("/dashboard/summary").status_code == 401


def test_dashboard_summary_for_an_empty_org(client):
    body = client.get("/dashboard/summary", headers=register(client)).json()
    assert body["mean_normalized_score"] is None and body["recent_evaluations"] == []
    assert body["counts"]["tasks"] == 0


def test_dashboard_page_is_served_with_security_headers(client):
    r = client.get("/dashboard")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "EvalForge" in r.text and "react@18.3.1" in r.text
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_request_ids_are_issued_and_sanitized(client):
    assert client.get("/health").headers["x-request-id"]
    assert client.get("/health", headers={"X-Request-ID": "trace-abc_123"}).headers["x-request-id"] == "trace-abc_123"
    too_long = client.get("/health", headers={"X-Request-ID": "x" * 80}).headers["x-request-id"]
    assert too_long != "x" * 80 and len(too_long) <= 64
    spaced = client.get("/health", headers={"X-Request-ID": "has space"}).headers["x-request-id"]
    assert spaced != "has space"  # anything outside [A-Za-z0-9_-] is replaced, so logs can't be spoofed
