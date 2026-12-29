"""Small, dependency-free statistics used for judge calibration."""
import math


def mean_abs_error(a: list[float], b: list[float]) -> float:
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def mean_bias(judge: list[float], human: list[float]) -> float:
    """Positive = judge scores higher than humans on average."""
    return sum(j - h for j, h in zip(judge, human)) / len(judge)


def within_tolerance(a: list[float], b: list[float], tol: float) -> float:
    return sum(1 for x, y in zip(a, b) if abs(x - y) <= tol) / len(a)


def pearson(a: list[float], b: list[float]) -> float | None:
    n = len(a)
    if n < 2:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va == 0 or vb == 0:
        return None
    return cov / math.sqrt(va * vb)


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(a: list[float], b: list[float]) -> float | None:
    return pearson(_ranks(a), _ranks(b))


# ---------------------------------------------------------------- agreement metrics (Phase 3)
def percent_agreement(a: list, b: list) -> float:
    return sum(1 for x, y in zip(a, b) if x == y) / len(a)


def cohens_kappa(a: list, b: list, categories=None, weighting: str = "none") -> float | None:
    """Chance-corrected agreement between two raters.

    weighting: "none" (nominal), "linear" or "quadratic" (ordinal: near-misses are penalized less).
    For ordinal weighting, `categories` must be the ordered list of possible labels (e.g. range(0, 11)).
    Returns None when kappa is undefined (fewer than 2 categories, or no chance disagreement).
    """
    if len(a) != len(b) or not a:
        raise ValueError("a and b must be non-empty and the same length")
    if weighting not in ("none", "linear", "quadratic"):
        raise ValueError("weighting must be none, linear or quadratic")
    cats = list(categories) if categories is not None else sorted(set(a) | set(b))
    k = len(cats)
    if k < 2:
        return None
    index = {c: i for i, c in enumerate(cats)}
    n = len(a)
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[index[x]][index[y]] += 1
    row = [sum(obs[i]) for i in range(k)]
    col = [sum(obs[i][j] for i in range(k)) for j in range(k)]

    def weight(i: int, j: int) -> float:
        if weighting == "none":
            return 0.0 if i == j else 1.0
        d = abs(i - j) / (k - 1)
        return d if weighting == "linear" else d * d

    observed = sum(weight(i, j) * obs[i][j] for i in range(k) for j in range(k))
    expected = sum(weight(i, j) * row[i] * col[j] / n for i in range(k) for j in range(k))
    if expected == 0:
        return None
    return 1 - observed / expected


def krippendorff_alpha(units: list[list[float]], level: str = "interval") -> float | None:
    """Krippendorff's alpha for any number of raters and missing data.

    `units` is one list of rating values per item (only the ratings that exist). level: nominal | interval.
    Units with fewer than 2 ratings are ignored. Returns None when undefined (no variation / too little data).
    """
    if level not in ("nominal", "interval"):
        raise ValueError("level must be nominal or interval")

    def delta(c, k) -> float:
        if level == "nominal":
            return 0.0 if c == k else 1.0
        return (c - k) ** 2

    pairable = [u for u in units if len(u) >= 2]
    n = sum(len(u) for u in pairable)
    if n < 2:
        return None
    d_o = 0.0
    for u in pairable:
        m = len(u)
        d_o += sum(delta(u[i], u[j]) for i in range(m) for j in range(m) if i != j) / (m - 1)
    d_o /= n
    values = [v for u in pairable for v in u]
    if level == "interval":  # sum over ordered pairs i != j of (vi - vj)^2, in closed form
        total = 2 * n * sum(v * v for v in values) - 2 * sum(values) ** 2
    else:  # ordered pairs with different values
        counts: dict = {}
        for v in values:
            counts[v] = counts.get(v, 0) + 1
        total = n * (n - 1) - sum(c * (c - 1) for c in counts.values())
    d_e = total / (n * (n - 1))
    if d_e == 0:
        return None
    return 1 - d_o / d_e
