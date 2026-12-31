"""Weak, transparent heuristics for 'this may be machine-written'.

No heuristic can prove authorship. These signals only prioritise answers for a human reviewer, and the
fairness report (fairness.py) exists to catch the case where they unfairly target a group of writers.
"""
import re
from statistics import mean, pstdev

NOTE = "Heuristic signals are weak evidence. Use them to prioritise human review, never as proof or to penalise."

# Leftovers of chat-assistant output: the only signals strong enough to call "likely".
BOILERPLATE = [
    r"\bas an ai(?: language model)?\b",
    r"\bas a large language model\b",
    r"\bi(?:'m| am) sorry,? but i (?:can(?:'|no)t|am unable)",
    r"\bi (?:cannot|can't) (?:assist|comply) with\b",
    r"^\s*(?:certainly|sure|absolutely)[!,.]\s+(?:here|i)\b",
    r"\bhere(?:'s| is) (?:a|an|the) (?:revised|improved|updated|rewritten|polished)\b",
    r"\bknowledge cutoff\b",
    r"\bi hope this helps\b",
]
STOCK_PHRASES = [
    "moreover", "furthermore", "in conclusion", "it is important to note", "it's important to note",
    "it is worth noting", "delve", "tapestry", "testament to", "plays a crucial role",
    "navigate the complexities", "multifaceted", "in today's",
]
_BOILERPLATE = [re.compile(p, re.I | re.M) for p in BOILERPLATE]


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def analyze(text: str) -> dict:
    words = len(text.split())
    signals: list[dict] = []
    score = 0.0

    boiler = [m.group(0).strip() for rx in _BOILERPLATE if (m := rx.search(text))]
    for phrase in boiler[:2]:
        signals.append({"name": "llm_boilerplate", "detail": f"contains assistant-style phrase: '{phrase[:60]}'"})
        score += 0.5

    if words >= 40:
        lowered = text.lower()
        hits = sum(lowered.count(p) for p in STOCK_PHRASES)
        density = hits * 100 / words
        if hits >= 2 and density >= 1.5:
            signals.append({"name": "stock_phrases", "detail": f"{hits} stock transition phrases in {words} words"})
            score += 0.25

    if words >= 60:
        lengths = [len(s.split()) for s in _sentences(text)]
        if len(lengths) >= 6 and mean(lengths) > 0:
            cv = pstdev(lengths) / mean(lengths)
            if cv < 0.25:
                signals.append({"name": "uniform_sentence_length", "detail": f"sentence length varies very little (CV {cv:.2f})"})
                score += 0.2

    score = min(1.0, score)
    if boiler or score >= 0.6:
        label = "likely"
    elif score >= 0.25:
        label = "possible"
    else:
        label = "none"
    return {"label": label, "score": round(score, 2), "signals": signals, "words": words, "note": NOTE}
