import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.environ.get("DATABASE_URL", "sqlite:///./dev.db")
    secret_key: str = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    access_token_minutes: int = int(os.environ.get("ACCESS_TOKEN_MINUTES", "60"))
    auto_create_tables: bool = os.environ.get("AUTO_CREATE_TABLES", "1") == "1"


settings = Settings()
