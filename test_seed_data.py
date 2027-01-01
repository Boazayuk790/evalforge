from datetime import datetime, timezone

from app import drift, reliability
from app.integrity import ai_signals, scorers, text
from app.seed_data import CODE_RESPONSES, RUBRIC, TEXT_TASKS, generate_dataset

NOW = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
DATA = generate_dataset(NOW)


def test_dataset_is_deterministic_and_sized_as_documented():
    assert generate_dataset(NOW)["responses"] == DATA["responses"]
    assert len(DATA["responses"]) == 3 * 12 + 2 and len(DATA["evaluations"]) == 38
    assert len(DATA["human"]) == 3 * 38 + 14  # three careful scorers on everything, one rubber-stamper on task 1
    assert len(DATA["code_responses"]) == len(CODE_RESPONSES) == len(DATA["code_runs"])


def test_scores_respect_the_rubric():
    maxes = {c["name"]: c["max_score"] for c in RUBRIC["criteria"]}
    for h in DATA["human"]:
        assert [i["name"] for i in h["items"]] == list(maxes) and 0 <= h["normalized"] <= 1
        assert all(0 <= i["score"] <= maxes[i["name"]] for i in h["items"])
    for e in DATA["evaluations"]:
        if e["status"] == "done":
            assert all(0 <= i["score"] <= maxes[i["name"]] for i in e["items"]) and e["calls"][-1]["status"] == "ok"


def test_only_the_planted_integrity_findings_exist():
    for task in range(3):
        items = [{"id": i, "text": r["content"]} for i, r in enumerate(DATA["responses"]) if r["task"] == task]
        pairs = [(p["a"], p["b"]) for p in text.find_duplicates(items, "text", 0.8)]
        assert sorted(pairs) == ([(2, 12), (3, 13)] if task == 0 else [])
    flagged = [i for i, r in enumerate(DATA["responses"])
               if r["author_type"] == "human" and ai_signals.analyze(r["content"])["label"] != "none"]
    assert flagged == [13] and ai_signals.analyze(DATA["responses"][13]["content"])["label"] == "likely"


def test_only_the_rubber_stamping_scorer_is_flagged():
    by_response: dict[int, dict[int, float]] = {}
    ids = {"owner": 1, "scorer1": 2, "scorer2": 3, "scorer3": 4}
    per_scorer: dict[str, list] = {}
    for h in DATA["human"]:
        by_response.setdefault(h["response"], {})[ids[h["scorer"]]] = h["normalized"]
        per_scorer.setdefault(h["scorer"], []).append((h["created_at"], tuple(i["score"] for i in h["items"])))
    stats, _ = reliability.flag_outliers(reliability.scorer_stats(by_response))
    assert [s["scorer_id"] for s in stats if s["flagged"]] == [4]
    verdicts = {s: scorers.scorer_fraud_signals(v) for s, v in per_scorer.items()}
    assert {s: v["status"] for s, v in verdicts.items()} == {"owner": "ok", "scorer1": "ok", "scorer2": "ok", "scorer3": "flagged"}


def test_judge_drift_is_detectable_and_failures_are_present():
    done = [e["normalized"] for e in DATA["evaluations"] if e["status"] == "done"]
    result = drift.detect_drift(done[:-10], done[-10:])
    assert result["status"] == "drift" and result["z"] > 3.5 and result["shift"] > 0.2
    assert sum(1 for e in DATA["evaluations"] if e["status"] == "failed") == 1
    calls = [c for e in DATA["evaluations"] for c in e["calls"]]
    assert len(calls) == 42 and sum(1 for c in calls if c["status"] != "ok") == 5


def test_code_runs_tell_three_different_stories():
    assert [(r["passed"], r["total"]) for r in DATA["code_runs"]] == [(3, 3), (1, 3), (0, 3)]
    assert {x["status"] for x in DATA["code_runs"][2]["results"]} == {"timeout"}


def test_reference_answers_are_real_topics():
    assert len(TEXT_TASKS) == 3 and all(len(t["sentences"]) == 6 for t in TEXT_TASKS)
