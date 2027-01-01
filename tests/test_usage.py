import pytest

from app import usage


def test_percentile_nearest_rank():
    data = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    assert usage.percentile(data, 50) == 50
    assert usage.percentile(data, 95) == 100
    assert usage.percentile([7], 95) == 7
    assert usage.percentile([], 50) is None
    assert usage.percentile([3, 1, 2], 50) == 2  # unsorted input is fine


def test_estimate_cost():
    assert usage.estimate_cost(1000, 500, 0.0, 0.0) is None  # prices not configured
    assert usage.estimate_cost(None, None, 1.0, 2.0) is None  # provider gave no token counts
    assert usage.estimate_cost(1_000_000, 500_000, 1.0, 2.0) == pytest.approx(2.0)
    assert usage.estimate_cost(100, None, 1.0, 2.0) == pytest.approx(0.0001)


def row(date="2026-01-01", model="m1", status="ok", ms=100, pt=10, ct=5, cost=None):
    return {"date": date, "model": model, "status": status, "latency_ms": ms,
            "prompt_tokens": pt, "completion_tokens": ct, "cost_usd": cost}


def test_summarize_calls():
    rows = [row(ms=100, cost=0.001), row(ms=200, status="invalid_output", cost=0.002),
            row("2026-01-02", "m2", ms=300, pt=None, ct=None), row("2026-01-02", "m2", ms=400, status="error")]
    s = usage.summarize_calls(rows)
    assert (s["n_calls"], s["n_ok"], s["success_rate"]) == (4, 2, 0.5)
    assert s["latency_p50_ms"] == 200 and s["latency_p95_ms"] == 400
    assert (s["prompt_tokens"], s["completion_tokens"]) == (30, 15)  # the call with unknown tokens adds nothing
    assert s["total_cost_usd"] == pytest.approx(0.003) and s["cost_note"] is None
    assert [m["model"] for m in s["by_model"]] == ["m1", "m2"] and s["by_model"][1]["avg_latency_ms"] == 350
    assert s["daily"] == [{"date": "2026-01-01", "calls": 2, "failures": 1, "avg_latency_ms": 150},
                          {"date": "2026-01-02", "calls": 2, "failures": 1, "avg_latency_ms": 350}]


def test_summarize_without_prices_explains_how_to_get_cost():
    s = usage.summarize_calls([row(), row()])
    assert s["total_cost_usd"] is None and "JUDGE_PRICE_INPUT_PER_M" in s["cost_note"]


def test_summarize_empty():
    s = usage.summarize_calls([])
    assert s["n_calls"] == 0 and s["success_rate"] is None and s["latency_p50_ms"] is None
    assert s["cost_note"] is None and s["daily"] == [] and s["by_model"] == []
