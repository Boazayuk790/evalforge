"""Synthetic demo dataset (pure Python, no database). Everything here is INVENTED for demonstration:
scores are generated from a made-up 'true quality' per answer, so they say nothing about any real judge."""
import random
from datetime import datetime, timedelta

from app.integrity import text as itext
from app.judge.parsing import normalized_score

RUBRIC = {
    "name": "Answer quality (demo)",
    "criteria": [
        {"name": "Accuracy", "description": "Is the explanation factually correct?", "max_score": 10, "weight": 2.0},
        {"name": "Clarity", "description": "Is it easy to follow?", "max_score": 5, "weight": 1.0},
        {"name": "Completeness", "description": "Does it cover the key points?", "max_score": 5, "weight": 1.0},
    ],
}

TEXT_TASKS = [
    {"title": "Explain how DNS works", "prompt": "Explain how DNS turns a domain name into an IP address.", "sentences": [
        "DNS translates human readable domain names into the numeric IP addresses computers use.",
        "When you type a name, your device asks a recursive resolver, usually run by your ISP or a public provider.",
        "If the resolver has no cached answer, it asks a root server, which points it to the right top level domain server.",
        "The top level domain server points it to the authoritative server for the domain, which holds the actual records.",
        "The resolver returns the IP address to your device and caches it for the record's time to live.",
        "Caching is why repeat visits are fast and why DNS changes can take time to spread."]},
    {"title": "Explain the TCP handshake", "prompt": "Explain how a TCP connection is established.", "sentences": [
        "TCP sets up a connection with a three way handshake before any data is sent.",
        "The client sends a SYN packet with an initial sequence number.",
        "The server replies with a SYN ACK, acknowledging the client's number and sending its own.",
        "The client answers with an ACK, and both sides now consider the connection established.",
        "Sequence numbers let each side detect lost, duplicated or reordered packets.",
        "Closing uses FIN and ACK packets so both directions shut down cleanly."]},
    {"title": "Explain photosynthesis", "prompt": "Explain how photosynthesis works.", "sentences": [
        "Photosynthesis converts light energy into chemical energy stored in sugar.",
        "It happens in chloroplasts, where chlorophyll absorbs mostly red and blue light.",
        "In the light reactions, light splits water, releasing oxygen and making ATP and NADPH.",
        "In the Calvin cycle, ATP and NADPH are used to fix carbon dioxide into glucose.",
        "The overall inputs are carbon dioxide, water and light, and the outputs are glucose and oxygen.",
        "Plants, algae and some bacteria do photosynthesis, and it supplies most of the oxygen in the air."]},
]
AUTHORS = [("llm", "model-a"), ("llm", "model-b"), ("human", "cohort-a"), ("human", "cohort-b")]
PER_TASK = 12

CODE_TASK = {"title": "Add two numbers", "prompt": "Read two integers on one line and print their sum.",
             "tests": [("1 2", "3"), ("5 5", "10"), ("0 0", "0")]}
CODE_RESPONSES = [
    ("human", "cohort-a", "a, b = map(int, input().split())\nprint(a + b)\n", "correct"),
    ("human", "cohort-b", "a, b = map(int, input().split())\nprint(a - b)\n", "buggy"),
    ("llm", "model-a", "while True:\n    pass\n", "loops"),
]

SCORERS = {"owner": 0.05, "scorer1": 0.07, "scorer2": 0.06}  # noise level of each careful human scorer
RUBBER_STAMP = ("scorer3", (2, 2, 2))  # rejects everything the same way, very quickly, on the first task only
JUDGE_BIAS, JUDGE_NOISE = 0.03, 0.07
DRIFT_LAST, DRIFT_SHIFT = 10, 0.5  # the judge's last 10 evaluations drift upward (a 'model update' made it lenient)
BOILERPLATE_PREFIX = "Certainly! Here is a revised explanation: "


def _clip(x: float) -> float:
    return min(1.0, max(0.0, x))


def scores_for(quality: float, rng: random.Random, noise: float, bias: float = 0.0) -> list[dict]:
    """Per-criterion whole-point scores for an answer of the given true quality (0-1)."""
    items = []
    for c in RUBRIC["criteria"]:
        target = _clip(quality + bias + rng.gauss(0, noise))
        items.append({"name": c["name"], "score": min(c["max_score"], max(0, round(target * c["max_score"]))),
                      "rationale": ""})
    return items


def _compose(sentences: list[str], quality: float, rng: random.Random, accepted: list[set]) -> str:
    """A unique answer: a random subset of the reference sentences, longer for better answers."""
    n = 2 + round(quality * 2)  # 2 to 4 sentences, so plenty of distinct combinations exist
    for _ in range(300):
        idx = sorted(rng.sample(range(len(sentences)), n))
        text = " ".join(sentences[i] for i in idx)
        shingles = itext.shingles(itext.text_tokens(text), itext.SHINGLE["text"])
        if all(itext.jaccard(shingles, other) < 0.7 for other in accepted):
            accepted.append(shingles)
            return text
    accepted.append(shingles)
    return text


def generate_dataset(now: datetime, seed: int = 42) -> dict:
    rng = random.Random(seed)
    responses, tasks = [], []

    for t_index, task in enumerate(TEXT_TASKS):
        tasks.append({"title": task["title"], "prompt": task["prompt"], "task_type": "text"})
        accepted: list[set] = []
        first_of_task = len(responses)
        for i in range(PER_TASK):
            q = round(rng.uniform(0.15, 0.95), 3)
            author_type, label = AUTHORS[i % len(AUTHORS)]
            responses.append({"task": t_index, "content": _compose(task["sentences"], q, rng, accepted), "q": q,
                              "author_type": author_type, "author_label": label})
        if t_index == 0:  # two planted integrity findings in the first task
            source = responses[first_of_task + 2]
            responses.append({"task": 0, "content": source["content"].replace(" the ", " a ", 1), "q": source["q"],
                              "author_type": "human", "author_label": "cohort-b"})
            responses.append({"task": 0, "content": BOILERPLATE_PREFIX + responses[first_of_task + 3]["content"],
                              "q": 0.5, "author_type": "human", "author_label": "cohort-a"})
    n_text = len(responses)

    start = now - timedelta(days=2)
    human = []
    for scorer, noise in SCORERS.items():
        t = start
        for r_index in range(n_text):
            t += timedelta(seconds=rng.randint(60, 180))
            items = scores_for(responses[r_index]["q"], rng, noise)
            human.append({"scorer": scorer, "response": r_index, "items": items,
                          "normalized": normalized_score(items, RUBRIC["criteria"]), "created_at": t})
    scorer_name, stamp = RUBBER_STAMP
    t = start
    for r_index in range(PER_TASK + 2):  # the whole first task, including the two planted answers
        t += timedelta(seconds=2)
        items = [{"name": c["name"], "score": s, "rationale": ""} for c, s in zip(RUBRIC["criteria"], stamp)]
        human.append({"scorer": scorer_name, "response": r_index, "items": items,
                      "normalized": normalized_score(items, RUBRIC["criteria"]), "created_at": t})

    evaluations, spacing = [], timedelta(hours=6)
    order = list(range(n_text))
    rng.shuffle(order)  # evaluations run in arbitrary order, not grouped by task or quality
    failed_position = 7
    for position, r_index in enumerate(order):
        at = now - spacing * (n_text - position)
        drifting = position >= n_text - DRIFT_LAST
        judged_q = _clip(responses[r_index]["q"] + JUDGE_BIAS + rng.gauss(0, JUDGE_NOISE) + (DRIFT_SHIFT if drifting else 0))
        items = scores_for(judged_q, rng, 0.03)
        for item in items:
            item["rationale"] = "Synthetic demo score."
        prompt_tokens = 450 + len(responses[r_index]["content"]) // 4

        def call(status, error=None):
            return {"status": status, "error": error, "prompt_tokens": prompt_tokens,
                    "completion_tokens": 90 + rng.randint(-20, 20), "latency_ms": int(max(300, rng.lognormvariate(6.9, 0.35)))}

        if position == failed_position:
            calls = [call("invalid_output", "Missing criteria: Clarity") for _ in range(3)]
            evaluations.append({"response": r_index, "status": "failed", "items": None, "normalized": None,
                                "calls": calls, "created_at": at, "error": "Invalid judge output: Missing criteria: Clarity"})
            continue
        calls = []
        if rng.random() < 0.10:
            calls.append(call("invalid_output", "Output is not valid JSON"))
        calls.append(call("ok"))
        evaluations.append({"response": r_index, "status": "done", "items": items,
                            "normalized": normalized_score(items, RUBRIC["criteria"]), "calls": calls,
                            "created_at": at, "error": None})

    code_runs = []
    for index, (author_type, label, content, kind) in enumerate(CODE_RESPONSES):
        tests = CODE_TASK["tests"]
        if kind == "correct":
            statuses = ["passed"] * 3
        elif kind == "buggy":
            statuses = ["wrong_output", "wrong_output", "passed"]
        else:
            statuses = ["timeout"] * 3
        results = [{"case": n + 1, "name": f"case {n + 1}", "passed": s == "passed", "status": s,
                    "runtime_ms": 10_000 if s == "timeout" else rng.randint(60, 140)} for n, s in enumerate(statuses)]
        passed = sum(1 for r in results if r["passed"])
        code_runs.append({"code_index": index, "results": results, "passed": passed, "total": len(tests),
                          "score": round(passed / len(tests), 4), "created_at": now - timedelta(hours=index + 1)})

    return {"rubric": RUBRIC, "tasks": tasks, "responses": responses, "human": human, "evaluations": evaluations,
            "code_task": CODE_TASK, "code_responses": CODE_RESPONSES, "code_runs": code_runs}
