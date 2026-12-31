"""Database-facing integrity reports (the detection logic lives in the pure modules next to this file)."""
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrity import ai_signals, fairness, scorers, text
from app.models import HumanScore, Response, Rubric, Task

MAX_RESPONSES = 300  # pairwise comparison cost grows with the square of this


def _author(r: Response) -> str:
    return f"{r.author_type}:{r.author_label}" if r.author_label else r.author_type


def task_integrity(db: Session, task: Task, threshold: float) -> dict:
    rows = db.scalars(
        select(Response).where(Response.task_id == task.id).order_by(Response.id.desc()).limit(MAX_RESPONSES)
    ).all()
    rows.reverse()  # oldest first, so pair ids are ascending
    kind = "code" if task.task_type == "code" else "text"
    by_id = {r.id: r for r in rows}

    pairs = []
    for p in text.find_duplicates([{"id": r.id, "text": r.content} for r in rows], kind, threshold):
        a, b = by_id[p["a"]], by_id[p["b"]]
        if a.author_type == "llm" and b.author_type == "llm":
            continue  # a model answering the same prompt twice is expected, not suspicious
        pairs.append({"response_a": a.id, "response_b": b.id, "similarity": p["similarity"], "exact": p["exact"],
                      "author_a": _author(a), "author_b": _author(b)})

    flags, fairness_rows, analysed = [], [], 0
    if kind == "text":
        for r in rows:
            if r.author_type != "human":
                continue
            analysed += 1
            result = ai_signals.analyze(r.content)
            fairness_rows.append((r.author_label or "(unlabelled)", result["label"] != "none"))
            if result["label"] != "none":
                flags.append({"response_id": r.id, "label": result["label"], "score": result["score"],
                              "signals": result["signals"]})

    notes = [ai_signals.NOTE]
    if kind == "code":
        notes.append("Code tasks: only duplicate detection applies (names, comments and formatting are ignored). "
                     "Very short canonical solutions can collide by chance.")
    if len(rows) == MAX_RESPONSES:
        notes.append(f"Only the most recent {MAX_RESPONSES} responses were compared")
    return {
        "task_id": task.id,
        "kind": kind,
        "n_responses": len(rows),
        "truncated": len(rows) == MAX_RESPONSES,
        "threshold": threshold,
        "duplicate_pairs": pairs,
        "n_ai_analyzed": analysed,
        "ai_flags": flags,
        "fairness": fairness.parity_report(fairness_rows) if kind == "text" else None,
        "notes": notes,
    }


def scorer_integrity(db: Session, rubric: Rubric) -> dict:
    rows = db.scalars(
        select(HumanScore)
        .where(HumanScore.org_id == rubric.org_id, HumanScore.rubric_id == rubric.id)
        .order_by(HumanScore.id)
    ).all()
    per_scorer: dict[int, list[tuple]] = defaultdict(list)
    for hs in rows:
        per_scorer[hs.scorer_id].append((hs.created_at, tuple(item["score"] for item in hs.scores)))
    return {
        "rubric_id": rubric.id,
        "scorers": [{"scorer_id": sid, **scorers.scorer_fraud_signals(subs)} for sid, subs in sorted(per_scorer.items())],
        "note": "Signals are prompts for review, not proof. Re-scoring a response keeps its original timestamp.",
    }
