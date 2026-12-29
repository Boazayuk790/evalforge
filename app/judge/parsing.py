"""Strict parsing and validation of rubric scores (shared by LLM judge and human scorers)."""
import json
import math
import re


class ScoreValidationError(ValueError):
    pass


def extract_json(raw: str):
    text = (raw or "").strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    raise ScoreValidationError("Output is not valid JSON")


def _is_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def validate_scores(items, criteria: list[dict], require_rationale: bool = False) -> list[dict]:
    """Every rubric criterion exactly once, scores numeric and within [0, max_score]."""
    if not isinstance(items, list):
        raise ScoreValidationError("'criteria' must be a list")
    by_name = {c["name"]: c for c in criteria}
    seen: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ScoreValidationError("Each criterion score must be an object")
        name = item.get("name")
        if not isinstance(name, str) or name not in by_name:
            raise ScoreValidationError(f"Unknown criterion: {name!r}")
        if name in seen:
            raise ScoreValidationError(f"Duplicate criterion: {name!r}")
        score = item.get("score")
        if not _is_number(score):
            raise ScoreValidationError(f"Score for {name!r} must be a number")
        max_score = by_name[name]["max_score"]
        if score < 0 or score > max_score:
            raise ScoreValidationError(f"Score for {name!r} must be between 0 and {max_score}")
        rationale = item.get("rationale", "")
        if not isinstance(rationale, str):
            raise ScoreValidationError(f"Rationale for {name!r} must be text")
        if require_rationale and not rationale.strip():
            raise ScoreValidationError(f"Rationale for {name!r} is required")
        seen[name] = {"name": name, "score": score, "rationale": rationale}
    missing = [n for n in by_name if n not in seen]
    if missing:
        raise ScoreValidationError(f"Missing criteria: {', '.join(missing)}")
    return [seen[c["name"]] for c in criteria]


def normalized_score(scored: list[dict], criteria: list[dict]) -> float:
    """Weighted average of score/max_score, in [0, 1]."""
    by_name = {c["name"]: c for c in criteria}
    total_weight = sum(c.get("weight", 1.0) for c in criteria)
    total = sum(
        (s["score"] / by_name[s["name"]]["max_score"]) * by_name[s["name"]].get("weight", 1.0) for s in scored
    )
    return round(total / total_weight, 6)


def parse_judge_output(raw: str, criteria: list[dict]) -> tuple[list[dict], float]:
    data = extract_json(raw)
    if not isinstance(data, dict) or "criteria" not in data:
        raise ScoreValidationError("JSON must be an object with a 'criteria' list")
    items = validate_scores(data["criteria"], criteria, require_rationale=True)
    return items, normalized_score(items, criteria)
