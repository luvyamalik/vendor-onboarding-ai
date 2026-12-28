"""Central application configuration.

Loads backend/.env without overriding an explicitly supplied process value.
Secret values stay in memory and are never written to logs by this module.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BACKEND_DIR / ".env"
REQUIRED_GROQ_MODEL = "qwen/qwen3.8-27b"


def load_environment() -> None:
    """Load backend/.env without overriding process environment variables."""
    load_dotenv(ENV_PATH, override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    database_url: str = ""
    cors_origins: str = ""
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "vendor-docs"
    jwt_secret: str = ""
    jwt_expire_minutes: int = 60
    login_max_failed_attempts: int = 5
    login_lockout_minutes: int = 15
    login_rate_limit: str = "10/minute"
    submit_rate_limit: str = "10/hour"
    signed_url_rate_limit: str = "60/hour"
    admin_review_rate_limit: str = "30/hour"
    worker_poll_seconds: float = 2.0
    audit_hash_key: str = ""
    groq_api_key: str = ""
    groq_model: str = REQUIRED_GROQ_MODEL
    extraction_mode: str = "live"
    tesseract_cmd: str = ""
    tessdata_prefix: str = ""
    pdf_page_cap: int = 3
    ocr_page_timeout_seconds: int = 20
    document_timeout_seconds: int = 540
    job_timeout_seconds: int = 2400
    worker_id: str = ""
    log_level: str = Field(default="INFO")

    @field_validator("groq_model", mode="before")
    @classmethod
    def validate_groq_model(cls, value: object) -> str:
        model = str(value or "").strip() or REQUIRED_GROQ_MODEL
        if model != REQUIRED_GROQ_MODEL:
            raise ValueError("GROQ_MODEL must be qwen/qwen3.8-27b.")
        return model

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    def safe_dict(self) -> dict[str, str | int]:
        """Return non-secret configuration values for diagnostics."""
        return {
            "app_env": self.app_env,
            "database_url_set": bool(self.database_url.strip()),
            "cors_origins": ",".join(self.cors_origin_list),
            "supabase_url_set": bool(self.supabase_url.strip()),
            "supabase_storage_bucket": self.supabase_storage_bucket,
            "extraction_mode": self.extraction_mode,
            "groq_model": self.groq_model,
            "pdf_page_cap": self.pdf_page_cap,
            "jwt_secret_set": bool(self.jwt_secret.strip()),
            "jwt_expire_minutes": self.jwt_expire_minutes,
            "login_max_failed_attempts": self.login_max_failed_attempts,
            "login_lockout_minutes": self.login_lockout_minutes,
            "login_rate_limit": self.login_rate_limit,
        }


@lru_cache
def get_settings() -> Settings:
    load_environment()
    return Settings()
