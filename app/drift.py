"""Pure drift detection: has the judge's scoring behaviour shifted compared with its own history?"""
from math import sqrt
from statistics import mean, pstdev

MIN_BASELINE = 10
MIN_RECENT = 5
Z_THRESHOLD = 3.0       # shift is statistically unlikely to be noise
EFFECT_THRESHOLD = 0.5  # ...and large relative to normal spread (Cohen's d, "medium")
STD_FLOOR = 0.02        # avoids divide-by-zero when the baseline is perfectly flat


def detect_drift(baseline: list[float], recent: list[float]) -> dict:
    out = {"status": "insufficient_data", "mean_baseline": None, "mean_recent": None,
           "shift": None, "effect_size": None, "z": None, "score_drift": False}
    if len(baseline) < MIN_BASELINE or len(recent) < MIN_RECENT:
        return out
    mb, mr = mean(baseline), mean(recent)
    std = max(pstdev(baseline), STD_FLOOR)
    shift = mr - mb
    effect = shift / std
    z = shift / (std / sqrt(len(recent)))
    drifted = abs(z) >= Z_THRESHOLD and abs(effect) >= EFFECT_THRESHOLD
    out.update(status="drift" if drifted else "stable", mean_baseline=mb, mean_recent=mr,
               shift=shift, effect_size=effect, z=z, score_drift=drifted)
    return out
