import httpx


class JudgeClientError(RuntimeError):
    """Transport or provider failure (network, rate limit, bad response shape)."""


class JudgeClient:
    name = "base"
    last_usage: dict | None = None  # {"prompt_tokens": int|None, "completion_tokens": int|None} after each call

    def generate(self, prompt: str) -> str:  # pragma: no cover - interface
        raise NotImplementedError


class GeminiJudgeClient(JudgeClient):
    def __init__(self, api_key: str, model: str, timeout: float = 60.0):
        if not api_key:
            raise JudgeClientError("GEMINI_API_KEY is not set")
        self.api_key, self.model, self.timeout = api_key, model, timeout
        self.name = f"gemini:{model}"

    def generate(self, prompt: str) -> str:
        self.last_usage = None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        try:
            r = httpx.post(url, json=body, headers={"x-goog-api-key": self.api_key}, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise JudgeClientError(f"Network error: {type(exc).__name__}") from exc
        if r.status_code != 200:
            raise JudgeClientError(f"Gemini returned HTTP {r.status_code}")
        try:
            data = r.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise JudgeClientError("Unexpected Gemini response shape") from exc
        meta = data.get("usageMetadata") or {}
        out_tokens = [meta.get("candidatesTokenCount"), meta.get("thoughtsTokenCount")]  # thinking tokens are billed as output
        self.last_usage = {
            "prompt_tokens": meta.get("promptTokenCount"),
            "completion_tokens": sum(t for t in out_tokens if t) if any(out_tokens) else None,
        }
        return text
