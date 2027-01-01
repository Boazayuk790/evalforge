import json
import re

from app.judge.client import JudgeClient


class ScriptedJudgeClient(JudgeClient):
    """Returns queued outputs in order; an Exception in the queue is raised. For tests."""

    name = "scripted"

    def __init__(self, outputs: list, usages: list | None = None):
        self.outputs = list(outputs)
        self.usages = list(usages) if usages else []
        self.calls = 0
        self.prompts: list[str] = []

    def generate(self, prompt: str) -> str:
        self.prompts.append(prompt)
        self.calls += 1
        self.last_usage = self.usages.pop(0) if self.usages else None
        item = self.outputs.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class HeuristicJudgeClient(JudgeClient):
    """Offline demo judge (JUDGE_PROVIDER=fake): scores ~70% of max for every criterion."""

    name = "fake:heuristic"

    def generate(self, prompt: str) -> str:
        block = re.search(r"<criteria>\s*(.*?)\s*</criteria>", prompt, re.S)
        criteria = json.loads(block.group(1)) if block else []
        return json.dumps(
            {"criteria": [{"name": c["name"], "score": round(c["max_score"] * 0.7, 1), "rationale": "demo score"} for c in criteria]}
        )
