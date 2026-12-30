"""Central application configuration.

Loads environment-specific files without overriding an explicitly supplied
process value. Demo mode never reads the development `.env` file.
Secret values stay in memory and are never written to logs by this module.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from dotenv import dotenv_values, load_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BACKEND_DIR / ".env"
DEV_ENV_PATH = BACKEND_DIR / ".env.development"
DEMO_ENV_PATH = BACKEND_DIR / ".env.demo"
REQUIRED_GROQ_MODEL = "qwen/qwen3.8-27b"
ALLOWED_APP_ENVS = {"development", "demo"}
MIN_SECRET_LENGTH = 32
MIN_SECRET_UNIQUE_CHARS = 10
SHA256_HEX_PATTERN = re.compile(r"^[0-9a-f]{64}$")
WEAK_SECRET_VALUES = {
    "changeme",
    "password",
    "secret",
    "jwt_secret",
    "audit_hash_key",
    "your-secret",
    "replace-me",
    "placeholder",
}


class ConfigurationError(Exception):
    """Raised when required runtime configuration is missing or unsafe."""


def _file_value(path: Path, key: str) -> str:
    if not path.exists():
        return ""
    values = dotenv_values(path)
    return str(values.get(key) or "").strip()


def resolve_app_env() -> str:
    process = os.environ.get("APP_ENV", "").strip().lower()
    if process:
        return process
    for path in (DEMO_ENV_PATH, DEV_ENV_PATH, ENV_PATH):
        peeked = _file_value(path, "APP_ENV").lower()
        if peeked:
            return peeked
    return "development"


def load_environment() -> None:
    """Load the env file for the active APP_ENV without overriding process values."""
    app_env = resolve_app_env()
    if app_env == "demo":
        if DEMO_ENV_PATH.exists():
            load_dotenv(DEMO_ENV_PATH, override=False)
        return
    if DEV_ENV_PATH.exists():
        load_dotenv(DEV_ENV_PATH, override=False)
    load_dotenv(ENV_PATH, override=False)


def database_host(url: str) -> str:
    return (urlparse(url.strip()).hostname or "").lower()


def secret_fingerprint(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def normalize_fingerprint(value: str) -> str:
    return value.strip().lower()


def secret_is_strong(value: str) -> bool:
    secret = value.strip()
    if len(secret) < MIN_SECRET_LENGTH:
        return False
    if secret.lower() in WEAK_SECRET_VALUES:
        return False
    if len(set(secret)) < MIN_SECRET_UNIQUE_CHARS:
        return False
    if len(set(secret)) == 1:
        return False
    return True


def development_identity_from_mapping(values: Mapping[str, str | None]) -> tuple[str, str]:
    """Return the configured development project ref and database host.

    These values must come from explicit configuration, never from local
    development `.env` files.
    """
    project_ref = str(values.get("DEVELOPMENT_SUPABASE_PROJECT_REF") or "").strip().lower()
    database_host_value = str(values.get("DEVELOPMENT_DATABASE_HOST") or "").strip().lower()
    if not database_host_value and project_ref:
        database_host_value = f"db.{project_ref}.supabase.co"
    if not project_ref and database_host_value.startswith("db.") and database_host_value.endswith(
        ".supabase.co"
    ):
        project_ref = database_host_value[3 : -len(".supabase.co")]
    return project_ref, database_host_value


def url_targets_development_project(
    url: str,
    *,
    project_ref: str,
    development_host: str,
) -> bool:
    text = url.strip()
    if not text:
        return False
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    username = (parsed.username or "").lower()
    lowered = text.lower()
    if development_host and host == development_host:
        return True
    if project_ref and (
        project_ref in host or project_ref in username or project_ref in lowered
    ):
        return True
    return False


def demo_development_target_error(
    *,
    database_url: str,
    supabase_url: str = "",
    values: Mapping[str, str | None] | None = None,
) -> str:
    """Return a demo refusal message, or an empty string when the target is allowed."""
    mapping = values if values is not None else os.environ
    project_ref, development_host = development_identity_from_mapping(mapping)
    if not project_ref and not development_host:
        return (
            "Demo configuration requires DEVELOPMENT_SUPABASE_PROJECT_REF "
            "or DEVELOPMENT_DATABASE_HOST."
        )
    if url_targets_development_project(
        database_url, project_ref=project_ref, development_host=development_host
    ):
        return "Demo DATABASE_URL must not use the development Supabase project."
    if url_targets_development_project(
        supabase_url, project_ref=project_ref, development_host=development_host
    ):
        return "Demo SUPABASE_URL must not use the development Supabase project."
    return ""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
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
    demo_session_rate_limit: str = "20/hour"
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
    development_supabase_project_ref: str = ""
    development_database_host: str = ""
    development_jwt_secret_sha256: str = ""
    development_audit_hash_key_sha256: str = ""

    @field_validator("groq_model", mode="before")
    @classmethod
    def validate_groq_model(cls, value: object) -> str:
        model = str(value or "").strip() or REQUIRED_GROQ_MODEL
        if model != REQUIRED_GROQ_MODEL:
            raise ValueError("GROQ_MODEL must be qwen/qwen3.8-27b.")
        return model

    @field_validator("app_env", mode="before")
    @classmethod
    def normalize_app_env(cls, value: object) -> str:
        env = str(value or "development").strip().lower() or "development"
        return env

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
            "demo_session_rate_limit": self.demo_session_rate_limit,
            "audit_hash_key_set": bool(self.audit_hash_key.strip()),
        }


def validate_settings(settings: Settings) -> None:
    """Fail closed on unsafe CORS and incomplete demo configuration."""
    env = settings.app_env.strip().lower()
    if env not in ALLOWED_APP_ENVS:
        raise ConfigurationError("APP_ENV must be development or demo.")
    if any(origin == "*" for origin in settings.cors_origin_list):
        raise ConfigurationError("CORS_ORIGINS cannot include '*'.")
    if env != "demo":
        return

    required = {
        "DATABASE_URL": settings.database_url,
        "SUPABASE_URL": settings.supabase_url,
        "SUPABASE_SERVICE_ROLE_KEY": settings.supabase_service_role_key,
        "JWT_SECRET": settings.jwt_secret,
        "AUDIT_HASH_KEY": settings.audit_hash_key,
        "GROQ_API_KEY": settings.groq_api_key,
        "CORS_ORIGINS": settings.cors_origins,
        "DEVELOPMENT_JWT_SECRET_SHA256": settings.development_jwt_secret_sha256,
        "DEVELOPMENT_AUDIT_HASH_KEY_SHA256": settings.development_audit_hash_key_sha256,
    }
    missing = [name for name, value in required.items() if not str(value).strip()]
    if missing:
        raise ConfigurationError("Demo configuration is incomplete: " + ", ".join(missing))
    if not secret_is_strong(settings.jwt_secret):
        raise ConfigurationError("JWT_SECRET must be an independently generated value of at least 32 characters.")
    if not secret_is_strong(settings.audit_hash_key):
        raise ConfigurationError(
            "AUDIT_HASH_KEY must be an independently generated value of at least 32 characters."
        )
    if settings.jwt_secret.strip() == settings.audit_hash_key.strip():
        raise ConfigurationError("JWT_SECRET and AUDIT_HASH_KEY must be independently generated.")

    jwt_fingerprint = normalize_fingerprint(settings.development_jwt_secret_sha256)
    audit_fingerprint = normalize_fingerprint(settings.development_audit_hash_key_sha256)
    if not SHA256_HEX_PATTERN.fullmatch(jwt_fingerprint):
        raise ConfigurationError("DEVELOPMENT_JWT_SECRET_SHA256 must be a SHA-256 hex digest.")
    if not SHA256_HEX_PATTERN.fullmatch(audit_fingerprint):
        raise ConfigurationError("DEVELOPMENT_AUDIT_HASH_KEY_SHA256 must be a SHA-256 hex digest.")
    demo_jwt_fingerprint = secret_fingerprint(settings.jwt_secret)
    demo_audit_fingerprint = secret_fingerprint(settings.audit_hash_key)
    if demo_jwt_fingerprint in {jwt_fingerprint, audit_fingerprint}:
        raise ConfigurationError("Demo JWT_SECRET must not reuse a development secret.")
    if demo_audit_fingerprint in {jwt_fingerprint, audit_fingerprint}:
        raise ConfigurationError("Demo AUDIT_HASH_KEY must not reuse a development secret.")

    if settings.extraction_mode.strip().lower() != "live":
        raise ConfigurationError("Demo EXTRACTION_MODE must be live.")
    if settings.supabase_storage_bucket.strip() != "vendor-docs":
        raise ConfigurationError("SUPABASE_STORAGE_BUCKET must be vendor-docs.")
    origins = settings.cors_origin_list
    if not any(origin.startswith("https://") for origin in origins):
        raise ConfigurationError("Demo CORS_ORIGINS must include the deployed HTTPS frontend origin.")

    target_error = demo_development_target_error(
        database_url=settings.database_url,
        supabase_url=settings.supabase_url,
        values={
            "DEVELOPMENT_SUPABASE_PROJECT_REF": settings.development_supabase_project_ref,
            "DEVELOPMENT_DATABASE_HOST": settings.development_database_host,
        },
    )
    if target_error:
        raise ConfigurationError(target_error)


@lru_cache
def get_settings() -> Settings:
    load_environment()
    settings = Settings()
    validate_settings(settings)
    return settings
