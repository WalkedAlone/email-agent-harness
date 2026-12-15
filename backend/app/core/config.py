"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="HARNESS_",
        env_file=(str(REPO_ROOT / ".env"), str(REPO_ROOT / "backend" / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Enterprise Email Agent Harness"
    app_version: str = "0.1.0"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://harness:harness@localhost:5432/harness"
    redis_url: str = "redis://localhost:6379/0"

    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket: str = "harness"
    s3_secure: bool = False

    secret_key: str = "dev-insecure-secret-key-change-in-production"
    master_key: str | None = None

    access_token_minutes: int = 30
    refresh_token_hours: int = 12
    refresh_idle_minutes: int = 60
    max_session_hours: int = 12
    challenge_token_minutes: int = 10

    bootstrap_password_ttl_hours: int = 24
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_email: str = "admin@example.com"
    password_min_length: int = 12
    login_max_attempts: int = 5
    login_lock_minutes: int = 15
    login_rate_limit_per_minute: int = 20
    invite_ttl_hours: int = 168

    cors_origins: str = "http://localhost:3000,http://localhost:3001"
    log_level: str = "INFO"
    mfa_issuer: str = "Enterprise Email Harness"
    default_model: str = "deepseek-chat"
    model_provider_mode: str = "mock"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
