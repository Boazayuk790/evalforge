import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.environ.get("DATABASE_URL", "sqlite:///./dev.db")
    redis_url: str = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    secret_key: str = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    access_token_minutes: int = int(os.environ.get("ACCESS_TOKEN_MINUTES", "60"))
    auto_create_tables: bool = os.environ.get("AUTO_CREATE_TABLES", "1") == "1"
    queue_mode: str = os.environ.get("QUEUE_MODE", "inline")  # celery | inline | none
    judge_provider: str = os.environ.get("JUDGE_PROVIDER", "fake")  # gemini | fake
    gemini_api_key: str = os.environ.get("GEMINI_API_KEY", "")
    gemini_model: str = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    judge_max_attempts: int = int(os.environ.get("JUDGE_MAX_ATTEMPTS", "3"))
    judge_price_input_per_m: float = float(os.environ.get("JUDGE_PRICE_INPUT_PER_M", "0"))  # USD per 1M input tokens
    judge_price_output_per_m: float = float(os.environ.get("JUDGE_PRICE_OUTPUT_PER_M", "0"))  # USD per 1M output tokens
    sandbox_image: str = os.environ.get("SANDBOX_IMAGE", "python:3.12-slim")
    sandbox_time_limit: float = float(os.environ.get("SANDBOX_TIME_LIMIT", "5"))
    sandbox_runtime: str = os.environ.get("SANDBOX_RUNTIME", "")  # e.g. runsc (gVisor) for stronger isolation


settings = Settings()
