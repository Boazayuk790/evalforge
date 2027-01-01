"""Pure helpers for latency / token / cost reporting."""
import math

from app.config import settings

NO_PRICE_NOTE = "Set JUDGE_PRICE_INPUT_PER_M and JUDGE_PRICE_OUTPUT_PER_M to estimate cost"


def current_prices() -> tuple[float, float]:
    return settings.judge_price_input_per_m, settings.judge_price_output_per_m


def estimate_cost(prompt_tokens, completion_tokens, price_in_per_m: float, price_out_per_m: float) -> float | None:
    """USD cost, or None when prices are not configured or the provider reported no token counts."""
    if not (price_in_per_m > 0 or price_out_per_m > 0):
        return None
    if prompt_tokens is None and completion_tokens is None:
        return None
    return ((prompt_tokens or 0) * price_in_per_m + (completion_tokens or 0) * price_out_per_m) / 1_000_000


def percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile (q in 0..100)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


def summarize_calls(rows: list[dict]) -> dict:
    """rows: [{"date","model","status","latency_ms","prompt_tokens","completion_tokens","cost_usd"}]"""
    n = len(rows)
    ok = sum(1 for r in rows if r["status"] == "ok")
    latencies = [r["latency_ms"] for r in rows]
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    total_cost = round(sum(costs), 6) if costs else None

    def tokens(key: str) -> int:
        return sum(r[key] for r in rows if r[key] is not None)

    by_model: dict[str, list[dict]] = {}
    by_day: dict[str, list[dict]] = {}
    for r in rows:
        by_model.setdefault(r["model"], []).append(r)
        by_day.setdefault(r["date"], []).append(r)

    def avg(rs: list[dict]) -> int:
        return round(sum(x["latency_ms"] for x in rs) / len(rs))

    return {
        "n_calls": n,
        "n_ok": ok,
        "success_rate": round(ok / n, 4) if n else None,
        "latency_p50_ms": percentile(latencies, 50),
        "latency_p95_ms": percentile(latencies, 95),
        "prompt_tokens": tokens("prompt_tokens"),
        "completion_tokens": tokens("completion_tokens"),
        "total_cost_usd": total_cost,
        "cost_note": NO_PRICE_NOTE if (n and total_cost is None) else None,
        "by_model": [
            {"model": m, "calls": len(rs), "success_rate": round(sum(1 for x in rs if x["status"] == "ok") / len(rs), 4),
             "avg_latency_ms": avg(rs)}
            for m, rs in sorted(by_model.items())
        ],
        "daily": [
            {"date": d, "calls": len(rs), "failures": sum(1 for x in rs if x["status"] != "ok"), "avg_latency_ms": avg(rs)}
            for d, rs in sorted(by_day.items())
        ],
    }
