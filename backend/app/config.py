"""Application settings for Jeolsemiein FastAPI + PostgreSQL backend."""

from __future__ import annotations

import os
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = (
        "postgresql+psycopg://jeolsemiein:jeolsemiein2026@localhost:5432/jeolsemiein"
    )
    app_secret_key: str = "jeolsemiein-dev-secret-change-in-production"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # Optional Sign in with Google (OAuth 2.0)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"

    # Optional AI provider API keys (BYOK)
    ai_default_provider: str = "gemini"
    ai_fallback_provider: str = "openai"
    ai_model: str = ""
    ai_endpoint: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    claude_api_key: str = ""
    custom_api_key: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def mask_secret(val: str | None) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "****"
    return f"{s[:4]}****{s[-4:]}"


def get_effective_db_url() -> str:
    test_url = os.environ.get("JEOLSEMIEIN_TEST_DB_URL", "").strip()
    if test_url:
        return test_url
    return get_settings().database_url
