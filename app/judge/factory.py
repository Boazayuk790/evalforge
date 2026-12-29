from app.config import settings
from app.judge.client import GeminiJudgeClient, JudgeClient, JudgeClientError
from app.judge.fake import HeuristicJudgeClient


def get_judge_client() -> JudgeClient:
    if settings.judge_provider == "gemini":
        return GeminiJudgeClient(settings.gemini_api_key, settings.gemini_model)
    if settings.judge_provider == "fake":
        return HeuristicJudgeClient()
    raise JudgeClientError(f"Unknown JUDGE_PROVIDER: {settings.judge_provider}")
