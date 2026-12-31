"""Signals that a human scorer is not really reading the work (rubber-stamping or clicking through)."""
from collections import Counter

MIN_SUBMISSIONS = 10
FAST_SECONDS = 5


def scorer_fraud_signals(subs: list[tuple]) -> dict:
    """subs: [(timestamp, (score per criterion, ...))] for ONE scorer. Signals are prompts for review, not proof."""
    n = len(subs)
    if n < MIN_SUBMISSIONS:
        return {"n": n, "status": "insufficient_data", "signals": []}
    subs = sorted(subs, key=lambda s: s[0])
    vectors = [tuple(v) for _, v in subs]
    signals = []

    vector, count = Counter(vectors).most_common(1)[0]
    if count / n >= 0.8:
        signals.append({"name": "repeated_identical_scores",
                        "detail": f"{count / n:.0%} of submissions have exactly the same scores"})

    if len(vectors[0]) >= 2:
        flat = sum(1 for v in vectors if len(set(v)) == 1) / n
        if flat >= 0.9:
            signals.append({"name": "straight_lining",
                            "detail": f"{flat:.0%} of submissions give every criterion the same score"})

    gaps = [(b[0] - a[0]).total_seconds() for a, b in zip(subs, subs[1:])]
    fast = sum(1 for g in gaps if g < FAST_SECONDS) / len(gaps)
    if fast >= 0.5:
        signals.append({"name": "implausibly_fast",
                        "detail": f"{fast:.0%} of submissions came under {FAST_SECONDS}s after the previous one"})

    return {"n": n, "status": "flagged" if signals else "ok", "signals": signals}
