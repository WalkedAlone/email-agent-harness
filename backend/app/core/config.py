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
    priority_model: str | None = None
    summary_model: str | None = None
    email_qa_model: str | None = None
    draft_model: str | None = None
    extraction_model: str | None = None
    model_api_base: str = "https://api.deepseek.com/v1"
    model_api_key: str | None = None
    model_timeout_seconds: float = 60.0

    # Email / P1
    max_mailboxes_per_user: int = 5
    initial_sync_days: int = 90
    sync_page_limit: int = 100
    email_body_excerpt_chars: int = 2000
    user_monthly_input_token_limit: int = 1_000_000
    user_monthly_output_token_limit: int = 200_000

    # P2: model policy, BYOK, quota, attachments, OCR, sending
    enterprise_monthly_input_token_limit: int = 50_000_000
    enterprise_monthly_output_token_limit: int = 10_000_000
    pii_masking_enabled: bool = True
    byok_enabled: bool = True
    allow_external_models: bool = True
    allow_attachment_full_text: bool = False
    user_daily_send_limit: int = 100
    max_attachment_bytes: int = 25 * 1024 * 1024
    max_attachments_per_message: int = 20
    attachment_extract_chars: int = 100_000
    auto_extract_attachments: bool = True
    auto_extract_max_attachments_per_sync: int = 20
    ocr_enabled: bool = True
    ocr_service_url: str | None = None
    ocr_timeout_seconds: float = 60.0
    ocr_daily_page_limit: int = 100
    ocr_max_pages: int = 100
    allow_zip_attachments: bool = False

    # P3: retention, backup, security policy
    trash_retention_days: int = 30
    attachment_temp_retention_days: int = 30
    email_cache_retention_days: int = 30
    email_metadata_retention_days: int = 180
    audit_log_retention_days: int = 365
    backup_retention_days: int = 30
    admin_refresh_idle_minutes: int = 30
    require_mfa_for_employees: bool = False

    # P4: automatic mailbox polling, auto analysis and chat memory
    auto_sync_enabled: bool = True
    auto_sync_interval_seconds: int = 60
    auto_sync_initial_delay_seconds: int = 10
    auto_analyze_new_messages: bool = True
    auto_analyze_max_messages_per_sync: int = 5
    chat_context_window_tokens: int = 1_000_000
    chat_max_output_tokens: int = 4096
    chat_email_excerpt_chars: int = 120_000
    chat_attachment_excerpt_chars: int = 120_000
    chat_history_fetch_limit: int = 2000
    chat_context_compress_ratio: float = 0.82
    chat_max_reference_emails: int = 10
    chat_max_reference_files: int = 10
    chat_long_term_memory_limit: int = 50
    chat_model: str | None = None
    triage_calibration_max_examples: int = 20
    new_mail_notifications_enabled: bool = True
    gmail_pubsub_topic: str | None = None
    gmail_pubsub_webhook_token: str | None = None

    # Heuristic natural-language date/time extraction from email text.
    local_timezone_offset_minutes: int = 480

    # Gmail OAuth (test/prod projects configured by enterprise later)
    gmail_client_id: str | None = None
    gmail_client_secret: str | None = None
    gmail_redirect_uri: str = "http://localhost:3000/accounts/gmail/callback"
    gmail_scopes: str = "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
