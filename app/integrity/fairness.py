"""Does a detector flag some groups of writers far more often than others?"""


def parity_report(rows: list[tuple[str, bool]], min_group: int = 10, ratio_threshold: float = 2.0,
                  min_rate: float = 0.2) -> dict:
    """rows: (group label, was_flagged). Warns when a group's flag rate is >= ratio_threshold x the overall rate."""
    total = len(rows)
    flagged = sum(1 for _, f in rows if f)
    overall = flagged / total if total else None
    groups: dict[str, list[int]] = {}
    for group, was_flagged in rows:
        n_flag = groups.setdefault(group, [0, 0])
        n_flag[0] += 1
        n_flag[1] += 1 if was_flagged else 0
    out = []
    for group, (n, n_flagged) in sorted(groups.items()):
        rate = n_flagged / n
        ratio = (rate / overall) if overall else None
        warning = bool(n >= min_group and ratio is not None and ratio >= ratio_threshold and rate >= min_rate)
        out.append({"group": group, "n": n, "flag_rate": round(rate, 4),
                    "ratio_to_overall": None if ratio is None else round(ratio, 2), "warning": warning})
    note = None
    if len(groups) < 2:
        note = "Needs at least two author_label groups to compare"
    elif not any(g["n"] >= min_group for g in out):
        note = f"No group has {min_group}+ analysed responses yet, so no warnings can be raised"
    return {"overall_flag_rate": None if overall is None else round(overall, 4), "groups": out, "note": note}
