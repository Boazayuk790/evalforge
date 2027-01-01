"""Collects judge-vs-human pairs from the database and builds the benchmark report."""
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import benchmark, metrics
from app.calibration import _bucket
from app.models import Evaluation, HumanScore, Response, Rubric

EXCERPT_CHARS = 140


def _excerpt(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= EXCERPT_CHARS else flat[: EXCERPT_CHARS - 1] + "\u2026"


def benchmark_report(db: Session, rubric: Rubric) -> dict:
    maxes = {c["name"]: c["max_score"] for c in rubric.criteria}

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
        latest[ev.response_id] = ev

    pairs, judge_models, scorers, units = [], set(), set(), []
    for response_id, rows in sorted(human.items()):
        ev = latest.get(response_id)
        if ev is None:
            continue
        judged = {c["name"]: c["score"] for c in ev.scores["criteria"]}
        hp, jp = {}, {}
        for name, mx in maxes.items():
            values = [next(s["score"] for s in h.scores if s["name"] == name) for h in rows]
            hp[name] = _bucket(sum(values) / len(values), mx)
            jp[name] = _bucket(judged[name], mx)
        pairs.append({"response_id": response_id, "h": sum(h.normalized_score for h in rows) / len(rows),
                      "j": ev.normalized_score, "hp": hp, "jp": jp})
        judge_models.add(ev.judge_model or "unknown")
        scorers.update(h.scorer_id for h in rows)
        if len(rows) >= 2:
            units.append([h.normalized_score for h in rows])

    top = benchmark.worst_cases(pairs, 5)
    if top:
        ids = [w["response_id"] for w in top]
        content = {r.id: r.content for r in db.scalars(select(Response).where(Response.id.in_(ids)))}
        by_id = {p["response_id"]: p for p in pairs}
        for response_id in ids:
            by_id[response_id]["excerpt"] = _excerpt(content.get(response_id, ""))

    return benchmark.build_report(
        pairs, maxes, rubric_id=rubric.id, rubric_name=rubric.name, judge_models=judge_models,
        n_scorers=len(scorers), human_alpha=metrics.krippendorff_alpha(units, "interval") if units else None,
        generated_at=datetime.now(timezone.utc).date().isoformat(),
    )
