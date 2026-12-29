from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import metrics
from app.models import Evaluation, HumanScore, Rubric


def _r(x: float | None, digits: int = 4) -> float | None:
    return None if x is None else round(x, digits)


def calibrate(db: Session, rubric: Rubric) -> dict:
    """Compare the LLM judge against human gold scores on responses that have both."""
    max_by_name = {c["name"]: c["max_score"] for c in rubric.criteria}

    human: dict[int, list[HumanScore]] = defaultdict(list)
    for hs in db.scalars(
        select(HumanScore).where(HumanScore.org_id == rubric.org_id, HumanScore.rubric_id == rubric.id)
    ):
        human[hs.response_id].append(hs)

    latest: dict[int, Evaluation] = {}
    for ev in db.scalars(
        select(Evaluation)
        .where(Evaluation.org_id == rubric.org_id, Evaluation.rubric_id == rubric.id, Evaluation.status == "done")
        .order_by(Evaluation.id)
    ):
        latest[ev.response_id] = ev  # later rows overwrite earlier ones

    judge_overall, human_overall = [], []
    judge_crit: dict[str, list[float]] = defaultdict(list)
    human_crit: dict[str, list[float]] = defaultdict(list)

    for response_id, scorers in human.items():
        ev = latest.get(response_id)
        if ev is None:
            continue
        human_overall.append(sum(h.normalized_score for h in scorers) / len(scorers))
        judge_overall.append(ev.normalized_score)
        judged = {c["name"]: c["score"] for c in ev.scores["criteria"]}
        for name, mx in max_by_name.items():
            vals = [next(s["score"] for s in h.scores if s["name"] == name) for h in scorers]
            human_crit[name].append(sum(vals) / len(vals) / mx)
            judge_crit[name].append(judged[name] / mx)

    n = len(judge_overall)
    if n == 0:
        return {"rubric_id": rubric.id, "n_pairs": 0, "mae": None, "bias": None, "pearson": None,
                "spearman": None, "within_0_1": None, "per_criterion_mae": {}}
    return {
        "rubric_id": rubric.id,
        "n_pairs": n,
        "mae": _r(metrics.mean_abs_error(judge_overall, human_overall)),
        "bias": _r(metrics.mean_bias(judge_overall, human_overall)),
        "pearson": _r(metrics.pearson(judge_overall, human_overall)),
        "spearman": _r(metrics.spearman(judge_overall, human_overall)),
        "within_0_1": _r(metrics.within_tolerance(judge_overall, human_overall, 0.1)),
        "per_criterion_mae": {k: _r(metrics.mean_abs_error(judge_crit[k], human_crit[k])) for k in max_by_name},
    }
