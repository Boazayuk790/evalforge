from app import drift, reliability

BASE = [2, 4, 6, 8, 9, 3]


def build(third):
    return {
        i: {1: b / 10, 2: (b + (1 if i % 2 == 0 else -1)) / 10, 3: third(i, b) / 10} for i, b in enumerate(BASE)
    }


def test_outlier_scorer_is_flagged_and_peers_are_not():
    stats, note = reliability.flag_outliers(reliability.scorer_stats(build(lambda i, b: 10 - b)))
    assert note is None
    assert {s["scorer_id"]: s["flagged"] for s in stats} == {1: False, 2: False, 3: True}
    assert "consensus" in next(s for s in stats if s["flagged"])["reason"]


def test_consistent_scorers_flag_nobody():
    stats, _ = reliability.flag_outliers(reliability.scorer_stats(build(lambda i, b: b + (-1 if i % 2 == 0 else 1))))
    assert not any(s["flagged"] for s in stats)


def test_two_scorers_cannot_be_singled_out():
    by = {i: {1: b / 10, 2: (b + 1) / 10} for i, b in enumerate(BASE)}
    stats, note = reliability.flag_outliers(reliability.scorer_stats(by))
    assert note and not any(s["flagged"] for s in stats)


def test_four_scorers_one_outlier():
    by = {i: {1: b / 10, 2: (b + 1) / 10, 3: (b - 1) / 10, 4: (10 - b) / 10} for i, b in enumerate(BASE)}
    stats, _ = reliability.flag_outliers(reliability.scorer_stats(by))
    assert [s["scorer_id"] for s in stats if s["flagged"]] == [4]


def test_scorers_with_too_few_shared_items_are_not_judged():
    by = {i: {1: 0.5, 2: 0.5, 3: 0.9} for i in range(3)}  # only 3 shared items each (< MIN_ITEMS)
    stats, note = reliability.flag_outliers(reliability.scorer_stats(by))
    assert note and not any(s["flagged"] for s in stats)


def test_interpret_alpha_bands():
    assert reliability.interpret_alpha(None) == "undefined"
    assert reliability.interpret_alpha(0.9) == "reliable"
    assert reliability.interpret_alpha(0.7) == "tentative"
    assert reliability.interpret_alpha(0.3) == "unreliable"


def test_drift_detected_on_large_shift():
    base = [0.45, 0.55] * 15
    r = drift.detect_drift(base, [0.8] * 10)
    assert r["status"] == "drift" and r["score_drift"] and r["shift"] > 0.2


def test_no_drift_when_recent_matches_baseline():
    base = [0.45, 0.55] * 15
    r = drift.detect_drift(base, [0.45, 0.55] * 5)
    assert r["status"] == "stable" and not r["score_drift"]


def test_small_shift_within_noise_is_not_flagged():
    base = [0.3, 0.7] * 15  # wide natural spread
    assert drift.detect_drift(base, [0.55] * 10)["status"] == "stable"


def test_drift_needs_enough_data():
    assert drift.detect_drift([0.5] * 3, [0.5] * 10)["status"] == "insufficient_data"
    assert drift.detect_drift([0.5] * 30, [0.9] * 2)["status"] == "insufficient_data"
