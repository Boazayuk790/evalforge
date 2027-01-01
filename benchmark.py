"""Benchmark statistics: how closely does the LLM judge agree with human labels, with honest uncertainty?"""
import math
import random
from statistics import mean

from app import metrics

METHOD = (
    "Each response is scored by the judge and by human labelers on the same rubric. Scores are normalized to 0-1 "
    "(weighted mean of score/max per criterion); human scores are averaged when several people scored the same item. "
    "Confidence intervals are percentile bootstrap intervals (1000 resamples of the paired items, fixed seed). "
    "Weighted kappa is quadratic-weighted Cohen's kappa on whole-point scores, averaged over criteria."
)
BANDS = [("low (human < 0.4)", 0.0, 0.4), ("mid (0.4 to 0.7)", 0.4, 0.7), ("high (human >= 0.7)", 0.7, 1.0001)]
LABELS = {
    "mae": "Mean absolute error (0-1, lower is better)",
    "bias": "Bias (+ = judge scores higher than humans)",
    "pearson": "Pearson correlation",
    "spearman": "Spearman rank correlation",
    "within_0_1": "Share of items within 0.1 of the human score",
    "weighted_kappa": "Weighted kappa (quadratic)",
}


def _r(x, d: int = 4):
    return None if x is None else round(x, d)


def _hj(pairs):
    return [p["h"] for p in pairs], [p["j"] for p in pairs]


def stat_mae(pairs):
    h, j = _hj(pairs)
    return metrics.mean_abs_error(j, h)


def stat_bias(pairs):
    h, j = _hj(pairs)
    return metrics.mean_bias(j, h)


def stat_pearson(pairs):
    h, j = _hj(pairs)
    return metrics.pearson(j, h)


def stat_spearman(pairs):
    h, j = _hj(pairs)
    return metrics.spearman(j, h)


def stat_within(pairs):
    h, j = _hj(pairs)
    return metrics.within_tolerance(j, h, 0.1)


def make_kappa_stat(maxes: dict[str, int]):
    def stat(pairs):
        kappas = []
        for name, mx in maxes.items():
            k = metrics.cohens_kappa([p["jp"][name] for p in pairs], [p["hp"][name] for p in pairs],
                                     categories=range(mx + 1), weighting="quadratic")
            if k is not None:
                kappas.append(k)
        return mean(kappas) if kappas else None

    return stat


def bootstrap_ci(items: list, stat, n_boot: int = 1000, seed: int = 0, alpha: float = 0.05):
    """Percentile bootstrap interval for stat(items). Returns (low, high) or None when it cannot be trusted."""
    n = len(items)
    if n < 5:
        return None
    rng = random.Random(seed)
    values = []
    for _ in range(n_boot):
        value = stat([items[rng.randrange(n)] for _ in range(n)])
        if value is not None and not math.isnan(value):
            values.append(value)
    if len(values) < n_boot * 0.5:  # statistic undefined on too many resamples (e.g. no variation)
        return None
    values.sort()
    low = values[int(alpha / 2 * len(values))]
    high = values[min(len(values) - 1, int((1 - alpha / 2) * len(values)))]
    return low, high


def bands(pairs: list[dict]) -> list[dict]:
    out = []
    for label, lo, hi in BANDS:
        group = [p for p in pairs if lo <= p["h"] < hi]
        if group:
            out.append({"band": label, "n": len(group), "mae": _r(stat_mae(group)), "bias": _r(stat_bias(group))})
    return out


def worst_cases(pairs: list[dict], k: int = 5) -> list[dict]:
    ranked = sorted(pairs, key=lambda p: (-abs(p["j"] - p["h"]), p["response_id"]))[:k]
    return [{"response_id": p["response_id"], "human": _r(p["h"]), "judge": _r(p["j"]), "diff": _r(p["j"] - p["h"]),
             "excerpt": p.get("excerpt", "")} for p in ranked]


def caveats(n: int, n_scorers: int, alpha) -> list[str]:
    notes = []
    if n == 0:
        return ["No items have both a human score and a finished judge evaluation yet."]
    if n < 30:
        notes.append(f"Very small sample (n={n}): the confidence intervals are wide and the numbers are anecdotal.")
    elif n < 100:
        notes.append(f"n={n} is below the 100+ items recommended for a benchmark; treat the intervals as rough.")
    if n_scorers <= 1:
        notes.append("Labels come from a single scorer, so human error and personal bias are not measured. "
                     "Have a second person label a subset and report agreement.")
    elif alpha is not None:
        notes.append(f"Human-human agreement (Krippendorff alpha {alpha:.2f}) is a practical ceiling: "
                     "a judge should not be expected to agree with humans more than humans agree with each other.")
    notes.append("Results describe these items, this rubric and this judge model only. "
                 "They do not show the judge is accurate on other tasks or after a model update.")
    return notes


def build_report(pairs: list[dict], maxes: dict[str, int], *, rubric_id: int, rubric_name: str, judge_models,
                 n_scorers: int, human_alpha, generated_at: str, n_boot: int = 1000, seed: int = 0) -> dict:
    n = len(pairs)
    stats = {"mae": stat_mae, "bias": stat_bias, "pearson": stat_pearson, "spearman": stat_spearman,
             "within_0_1": stat_within, "weighted_kappa": make_kappa_stat(maxes)}
    out = {}
    for name, fn in stats.items():
        estimate = fn(pairs) if n else None
        ci = bootstrap_ci(pairs, fn, n_boot, seed) if n else None
        out[name] = {"estimate": _r(estimate), "ci_low": _r(ci[0]) if ci else None, "ci_high": _r(ci[1]) if ci else None}
    return {
        "rubric_id": rubric_id, "rubric_name": rubric_name, "generated_at": generated_at, "n_items": n,
        "n_scorers": n_scorers, "judge_models": sorted(judge_models), "human_alpha": _r(human_alpha),
        "metrics": out, "bands": bands(pairs), "worst_cases": worst_cases(pairs),
        "caveats": caveats(n, n_scorers, human_alpha), "method": METHOD,
    }


def _fmt(x):
    return "n/a" if x is None else f"{x:.3f}"


def render_markdown(report: dict) -> str:
    r = report
    lines = [
        f"# Judge benchmark: {r['rubric_name']}",
        "",
        f"_Generated {r['generated_at']} | {r['n_items']} items | human scorers: {r['n_scorers']} | "
        f"judge model(s): {', '.join(r['judge_models']) or 'none yet'}_",
        "",
        "## Results",
        "",
        "| Metric | Estimate | 95% CI |",
        "|---|---|---|",
    ]
    for key, label in LABELS.items():
        m = r["metrics"][key]
        ci = "n/a" if m["ci_low"] is None else f"{m['ci_low']:.3f} to {m['ci_high']:.3f}"
        lines.append(f"| {label} | {_fmt(m['estimate'])} | {ci} |")
    if r["human_alpha"] is not None:
        lines += ["", f"Human-human agreement (Krippendorff alpha): **{r['human_alpha']:.3f}**"]
    if r["bands"]:
        lines += ["", "## Where the judge is weaker", "", "| Human score band | Items | MAE | Bias |", "|---|---|---|---|"]
        lines += [f"| {b['band']} | {b['n']} | {_fmt(b['mae'])} | {_fmt(b['bias'])} |" for b in r["bands"]]
    if r["worst_cases"]:
        lines += ["", "## Largest disagreements", "", "| Response | Human | Judge | Difference | Excerpt |", "|---|---|---|---|---|"]
        for w in r["worst_cases"]:
            excerpt = (w["excerpt"] or "").replace("|", "\\|").replace("\n", " ")
            lines.append(f"| #{w['response_id']} | {_fmt(w['human'])} | {_fmt(w['judge'])} | {w['diff']:+.3f} | {excerpt} |")
    lines += ["", "## Caveats", ""] + [f"- {c}" for c in r["caveats"]]
    lines += ["", "## Method", "", r["method"], ""]
    return "\n".join(lines)
