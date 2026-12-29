"""Database-facing reports: reviewer reliability and judge drift (the math lives in metrics/reliability/drift)."""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import drift, metrics, reliability
from app.models import Evaluation, HumanScore, Rubric


def _r(x: float | None, digits: int = 4) -> float | None:
    return None if x is None else round(x, digits)


def reliability_report(db: Session, rubric: Rubric) -> dict:
    max_by_name = {c["name"]: c["max_score"] for c in rubric.criteria}
    rows = db.scalars(
        select(HumanScore).where(HumanScore.org_id == rubric.org_id, HumanScore.rubric_id == rubric.id)
    ).all()

    overall: dict[int, dict[int, float]] = defaultdict(dict)  # response -> scorer -> normalized score
    per_crit: dict[str, dict[int, dict[int, float]]] = {name: defaultdict(dict) for name in max_by_name}
    for hs in rows:
        overall[hs.response_id][hs.scorer_id] = hs.normalized_score
        for item in hs.scores:
            if item["name"] in per_crit:
                per_crit[item["name"]][hs.response_id][hs.scorer_id] = item["score"] / max_by_name[item["name"]]

    alpha = metrics.krippendorff_alpha([list(s.values()) for s in overall.values()], "interval")
    alpha_by_criterion = {
        name: _r(metrics.krippendorff_alpha([list(s.values()) for s in by_resp.values()], "interval"))
        for name, by_resp in per_crit.items()
    }
    stats, note = reliability.flag_outliers(reliability.scorer_stats(overall))
    scorers = [
        {**s, "mae_vs_consensus": _r(s["mae_vs_consensus"]), "bias_vs_consensus": _r(s["bias_vs_consensus"])}
        for s in stats
    ]
    return {
        "rubric_id": rubric.id,
        "n_scorers": len({hs.scorer_id for hs in rows}),
        "n_multi_scored": sum(1 for s in overall.values() if len(s) >= 2),
        "alpha": _r(alpha),
        "alpha_label": reliability.interpret_alpha(alpha),
        "alpha_per_criterion": alpha_by_criterion,
        "scorers": scorers,
        "note": note,
    }


def drift_report(db: Session, rubric: Rubric, window: int) -> dict:
    """Compare the judge's most recent `window` evaluations with everything before them."""
    terminal = db.scalars(
        select(Evaluation)
        .where(
            Evaluation.org_id == rubric.org_id,
            Evaluation.rubric_id == rubric.id,
            Evaluation.status.in_(("done", "failed")),
        )
        .order_by(Evaluation.id)
    ).all()
    recent = terminal[-window:]
    baseline = terminal[:-window]

    def scores(evals):
        return [e.normalized_score for e in evals if e.status == "done" and e.normalized_score is not None]

    def failure_rate(evals):
        return (sum(1 for e in evals if e.status == "failed") / len(evals)) if evals else None

    def models(evals):
        return {e.judge_model for e in evals if e.judge_model}

    result = drift.detect_drift(scores(baseline), scores(recent))
    base_fail, recent_fail = failure_rate(baseline), failure_rate(recent)
    new_models = models(recent) - models(baseline)
    model_changed = bool(new_models) and bool(models(baseline))

    alerts = []
    if result["score_drift"]:
        direction = "higher" if result["shift"] > 0 else "lower"
        alerts.append(
            f"Judge scores are {abs(result['shift']):.2f} {direction} than its historical average "
            f"(effect size {result['effect_size']:.1f})"
        )
    if model_changed:
        alerts.append(f"Judge model changed: {', '.join(sorted(new_models))} appeared in the recent window")
    if recent_fail is not None and recent_fail >= 0.2 and recent_fail > (base_fail or 0) + 0.1:
        alerts.append(f"Failure rate is {recent_fail:.0%} in the recent window")

    return {
        "rubric_id": rubric.id,
        "window": window,
        "status": result["status"],
        "baseline_n": len(scores(baseline)),
        "recent_n": len(scores(recent)),
        "mean_baseline": _r(result["mean_baseline"]),
        "mean_recent": _r(result["mean_recent"]),
        "shift": _r(result["shift"]),
        "effect_size": _r(result["effect_size"], 2),
        "z": _r(result["z"], 2),
        "score_drift": result["score_drift"],
        "judge_model_changed": model_changed,
        "baseline_failure_rate": _r(base_fail),
        "recent_failure_rate": _r(recent_fail),
        "alerts": alerts,
    }
