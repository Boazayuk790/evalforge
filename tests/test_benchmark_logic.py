import pytest

from app import benchmark as bm
from app.config import normalize_database_url

MAXES = {"Accuracy": 10}


def pair(i, h, j):
    hp, jp = round(h * 10), round(j * 10)
    return {"response_id": i, "h": h, "j": j, "hp": {"Accuracy": hp}, "jp": {"Accuracy": jp}, "excerpt": f"answer {i}"}


def biased_judge(n=40, bias=0.1):
    humans = [0.2 + 0.6 * ((i * 7) % n) / n for i in range(n)]
    return [pair(i, h, min(1.0, h + bias)) for i, h in enumerate(humans)]


def test_bootstrap_is_deterministic_and_brackets_the_estimate():
    pairs = biased_judge()
    a = bm.bootstrap_ci(pairs, bm.stat_bias, seed=1)
    b = bm.bootstrap_ci(pairs, bm.stat_bias, seed=1)
    assert a == b
    assert a[0] <= bm.stat_bias(pairs) <= a[1]
    assert 0.05 < a[0] and a[1] < 0.15  # a steady +0.1 judge bias is recovered tightly


def test_interval_narrows_with_more_data():
    noisy = lambda n: [pair(i, (i % 10) / 10, ((i * 3) % 10) / 10) for i in range(n)]  # noqa: E731
    small = bm.bootstrap_ci(noisy(10), bm.stat_mae, seed=3)
    large = bm.bootstrap_ci(noisy(200), bm.stat_mae, seed=3)
    assert (large[1] - large[0]) < (small[1] - small[0])


def test_too_little_data_gives_no_interval():
    assert bm.bootstrap_ci(biased_judge(4), bm.stat_mae) is None
    assert bm.bootstrap_ci([], bm.stat_mae) is None


def test_perfect_agreement():
    pairs = [pair(i, i / 10, i / 10) for i in range(10)]
    report = bm.build_report(pairs, MAXES, rubric_id=1, rubric_name="R", judge_models={"m"}, n_scorers=2,
                             human_alpha=0.9, generated_at="2026-01-01")
    m = report["metrics"]
    assert m["mae"] == {"estimate": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    assert m["pearson"]["estimate"] == 1.0 and m["weighted_kappa"]["estimate"] == 1.0 and m["within_0_1"]["estimate"] == 1.0


def test_bands_and_worst_cases():
    pairs = [pair(1, 0.1, 0.5), pair(2, 0.3, 0.3), pair(3, 0.5, 0.5), pair(4, 0.9, 0.6), pair(5, 0.95, 0.95)]
    bands = {b["band"]: b for b in bm.bands(pairs)}
    assert bands["low (human < 0.4)"]["n"] == 2 and bands["low (human < 0.4)"]["bias"] == pytest.approx(0.2)
    assert bands["high (human >= 0.7)"]["mae"] == pytest.approx(0.15)
    worst = bm.worst_cases(pairs, 2)
    assert [w["response_id"] for w in worst] == [1, 4] and worst[0]["diff"] == pytest.approx(0.4)
    assert worst[1]["diff"] == pytest.approx(-0.3) and worst[0]["excerpt"] == "answer 1"


def test_caveats_are_honest_about_small_samples_and_single_labelers():
    assert "No items" in bm.caveats(0, 0, None)[0]
    small = " ".join(bm.caveats(12, 1, None))
    assert "Very small sample" in small and "single scorer" in small
    mid = " ".join(bm.caveats(60, 2, 0.81))
    assert "below the 100" in mid and "0.81" in mid and "ceiling" in mid
    assert not any("sample" in c for c in bm.caveats(150, 2, 0.8))


def test_empty_report_does_not_crash():
    report = bm.build_report([], MAXES, rubric_id=1, rubric_name="R", judge_models=set(), n_scorers=0,
                             human_alpha=None, generated_at="2026-01-01")
    assert report["n_items"] == 0 and report["metrics"]["mae"]["estimate"] is None and report["bands"] == []
    assert "n/a" in bm.render_markdown(report)


def test_markdown_report_contains_everything_a_reader_needs():
    report = bm.build_report(biased_judge(50), MAXES, rubric_id=1, rubric_name="Answer quality",
                             judge_models={"gemini:x"}, n_scorers=2, human_alpha=0.82, generated_at="2026-12-31")
    report["worst_cases"][0]["excerpt"] = "pipes | and\nnewlines"
    md = bm.render_markdown(report)
    for needle in ("# Judge benchmark: Answer quality", "2026-12-31", "50 items", "gemini:x", "| Metric | Estimate | 95% CI |",
                   "Mean absolute error", "Krippendorff alpha): **0.820**", "## Where the judge is weaker",
                   "## Largest disagreements", "## Caveats", "## Method", "bootstrap"):
        assert needle in md
    assert "pipes \\| and newlines" in md  # characters that would break a markdown table are escaped


def test_database_url_normalization_for_hosting_providers():
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql+psycopg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("sqlite:///./dev.db") == "sqlite:///./dev.db"
