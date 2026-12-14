from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_path: Path = BACKEND_DIR / "data" / "recall.db"
    upload_dir: Path = BACKEND_DIR / "data" / "uploads"
    max_upload_mb: int = 20
    max_pages: int = 50
    max_chars: int = 80_000

    # Comma-separated provider order, e.g. "gemini,groq". "fake" is for tests only.
    llm_providers: str = "gemini,groq"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    # A second Gemini model with its own free quota, tried when the first is busy. Empty = off.
    gemini_fallback_model: str = "gemini-3.1-flash-lite"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # "schema" = send JSON schema, "object" = JSON mode only. Output is validated either way.
    llm_json_mode: str = "schema"
    llm_timeout_seconds: float = 90.0
    # Minimum seconds between calls per provider (Gemini free tier is ~15 requests/minute).
    gemini_min_interval: float = 4.5
    groq_min_interval: float = 10.0  # Groq free tier allows only ~8k tokens per minute


@lru_cache
def get_settings() -> Settings:
    return Settings()
