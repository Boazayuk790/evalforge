"""Pure logic for reviewer reliability: who agrees with their peers, and who is an outlier."""
from statistics import median

MIN_ITEMS = 5      # shared items a scorer needs before they can be flagged
MIN_SCORERS = 3    # with only 2 scorers the gap is symmetric, so nobody can be singled out
FLOOR_MAE = 0.15   # never flag a scorer whose average gap to the consensus is below this (0-1 scale)
FLOOR_SIGMA = 0.05


def interpret_alpha(alpha: float | None) -> str:
    """Krippendorff's own guidance: >=0.80 reliable, 0.667-0.80 tentative, below that unreliable."""
    if alpha is None:
        return "undefined"
    if alpha >= 0.8:
        return "reliable"
    if alpha >= 0.667:
        return "tentative"
    return "unreliable"


def scorer_stats(by_response: dict[int, dict[int, float]]) -> list[dict]:
    """by_response: response_id -> {scorer_id: normalized_score}.

    Each scorer is compared with the MEDIAN score of everyone on every shared response. The median is used
    (not the mean) so one bad scorer cannot drag the consensus toward themselves.
    """
    diffs: dict[int, list[float]] = {}
    for scores in by_response.values():
        if len(scores) < 2:
            continue
        consensus = median(scores.values())
        for scorer_id, value in scores.items():
            diffs.setdefault(scorer_id, []).append(value - consensus)
    return [
        {
            "scorer_id": scorer_id,
            "n_items": len(d),
            "mae_vs_consensus": sum(abs(x) for x in d) / len(d),
            "bias_vs_consensus": sum(d) / len(d),
            "flagged": False,
            "reason": None,
        }
        for scorer_id, d in sorted(diffs.items())
    ]


def flag_outliers(stats: list[dict]) -> tuple[list[dict], str | None]:
    """Flag scorers whose gap to their peers is far above the typical scorer (robust median + MAD rule)."""
    eligible = [s for s in stats if s["n_items"] >= MIN_ITEMS]
    if len(eligible) < MIN_SCORERS:
        return stats, f"Need at least {MIN_SCORERS} scorers with {MIN_ITEMS}+ shared items to flag outliers"
    maes = [s["mae_vs_consensus"] for s in eligible]
    med = median(maes)
    mad = median(abs(m - med) for m in maes)
    threshold = med + 3 * max(1.4826 * mad, FLOOR_SIGMA)
    for s in eligible:
        if s["mae_vs_consensus"] > threshold and s["mae_vs_consensus"] > FLOOR_MAE:
            s["flagged"] = True
            s["reason"] = (
                f"Average gap to the consensus is {s['mae_vs_consensus']:.2f}, "
                f"well above the typical {med:.2f}"
            )
    return stats, None
