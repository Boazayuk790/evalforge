import os
from dataclasses import dataclass


def normalize_database_url(url: str) -> str:
    """Hosting providers hand out postgres:// or postgresql:// URLs; SQLAlchemy needs to be told to use psycopg 3."""
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


@dataclass(frozen=True)
class Settings:
    database_url: str = normalize_database_url(os.environ.get("DATABASE_URL", "sqlite:///./dev.db"))
    redis_url: str = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    secret_key: str = os.environ.get("SECRET_KEY", "dev-only-secret-change-me-before-any-real-deployment")
    access_token_minutes: int = int(os.environ.get("ACCESS_TOKEN_MINUTES", "60"))
    auto_create_tables: bool = os.environ.get("AUTO_CREATE_TABLES", "1") == "1"
    queue_mode: str = os.environ.get("QUEUE_MODE", "inline")  # celery | inline | none
    judge_provider: str = os.environ.get("JUDGE_PROVIDER", "fake")  # gemini | fake
    gemini_api_key: str = os.environ.get("GEMINI_API_KEY", "")
    gemini_model: str = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    judge_max_attempts: int = int(os.environ.get("JUDGE_MAX_ATTEMPTS", "3"))
    judge_price_input_per_m: float = float(os.environ.get("JUDGE_PRICE_INPUT_PER_M", "0"))  # USD per 1M input tokens
    judge_price_output_per_m: float = float(os.environ.get("JUDGE_PRICE_OUTPUT_PER_M", "0"))  # USD per 1M output tokens
    allow_registration: bool = os.environ.get("ALLOW_REGISTRATION", "1") == "1"  # set 0 on a public demo
    seed_demo: bool = os.environ.get("SEED_DEMO", "0") == "1"  # fill an empty database with synthetic demo data
    sandbox_image: str = os.environ.get("SANDBOX_IMAGE", "python:3.12-slim")
    sandbox_time_limit: float = float(os.environ.get("SANDBOX_TIME_LIMIT", "5"))
    sandbox_runtime: str = os.environ.get("SANDBOX_RUNTIME", "")  # e.g. runsc (gVisor) for stronger isolation


settings = Settings()
