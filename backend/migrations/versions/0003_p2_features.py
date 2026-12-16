"""P2 drafts, outbox, rules, extraction, BYOK and attachment content.

Revision ID: 0003_p2_drafts_rules_byok_extract
Revises: 0002_p1_email_inbox_ai
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_p2_features"
down_revision: str | None = "0002_p1_email_inbox_ai"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("attachments", sa.Column("content", sa.LargeBinary(), nullable=True))
    op.add_column(
        "attachments",
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("attachments", sa.Column("extraction_error", sa.Text(), nullable=True))
    op.add_column(
        "attachments", sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.add_column(
        "usage_ledger",
        sa.Column("provider", sa.String(length=64), nullable=False, server_default=""),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("model_source", sa.String(length=32), nullable=False, server_default="company"),
    )
    op.add_column("usage_ledger", sa.Column("credential_id", sa.String(length=36), nullable=True))
    op.add_column(
        "usage_ledger",
        sa.Column("ocr_pages", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("tool_calls", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("embedding_tokens", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("storage_gb_days", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "usage_ledger",
        sa.Column("mailbox_sync_count", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "email_drafts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("thread_id", sa.String(length=36), nullable=True),
        sa.Column("source_message_id", sa.String(length=36), nullable=True),
        sa.Column("mode", sa.String(length=32), nullable=False, server_default="new"),
        sa.Column("to_addresses", sa.JSON(), nullable=True),
        sa.Column("cc_addresses", sa.JSON(), nullable=True),
        sa.Column("bcc_addresses", sa.JSON(), nullable=True),
        sa.Column("subject", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("body_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("body_html", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column(
            "generated_by_ai", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_email_drafts_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["email_accounts.id"],
            name="fk_email_drafts_account_id_email_accounts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["thread_id"],
            ["email_threads.id"],
            name="fk_email_drafts_thread_id_email_threads",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_message_id"],
            ["email_messages.id"],
            name="fk_email_drafts_source_message_id_email_messages",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_email_drafts"),
    )
    op.create_index(
        "ix_email_drafts_user_updated", "email_drafts", ["user_id", "updated_at"], unique=False
    )
    op.create_index(
        "ix_email_drafts_account_id", "email_drafts", ["account_id"], unique=False
    )

    op.create_table(
        "outbox",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("draft_id", sa.String(length=36), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=True),
        sa.Column("approved_by", sa.String(length=36), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provider_message_id", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_outbox_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["account_id"],
            ["email_accounts.id"],
            name="fk_outbox_account_id_email_accounts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["email_drafts.id"],
            name="fk_outbox_draft_id_email_drafts",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_outbox"),
        sa.UniqueConstraint("idempotency_key", name="uq_outbox_idempotency_key"),
    )
    op.create_index(
        "ix_outbox_status_next_attempt", "outbox", ["status", "next_attempt_at"], unique=False
    )
    op.create_index("ix_outbox_user_id", "outbox", ["user_id"], unique=False)

    op.create_table(
        "automation_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "trigger", sa.String(length=64), nullable=False, server_default="message_received"
        ),
        sa.Column("conditions", sa.JSON(), nullable=True),
        sa.Column("actions", sa.JSON(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("approved_by", sa.String(length=36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_automation_rules_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_automation_rules"),
    )
    op.create_index(
        "ix_automation_rules_user_status",
        "automation_rules",
        ["user_id", "status"],
        unique=False,
    )

    op.create_table(
        "rule_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("rule_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("message_id", sa.String(length=36), nullable=True),
        sa.Column("matched", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="applied"),
        sa.Column("actions", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["rule_id"],
            ["automation_rules.id"],
            name="fk_rule_runs_rule_id_automation_rules",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_rule_runs"),
    )
    op.create_index(
        "ix_rule_runs_rule_created", "rule_runs", ["rule_id", "created_at"], unique=False
    )
    op.create_index("ix_rule_runs_message_id", "rule_runs", ["message_id"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("resource_type", sa.String(length=64), nullable=True),
        sa.Column("resource_id", sa.String(length=36), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_notifications_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
    )
    op.create_index(
        "ix_notifications_user_created", "notifications", ["user_id", "created_at"], unique=False
    )

    op.create_table(
        "extracted_tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=True),
        sa.Column("message_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("assignee", sa.String(length=255), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="candidate"),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="model"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_extracted_tasks_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["email_messages.id"],
            name="fk_extracted_tasks_message_id_email_messages",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_extracted_tasks"),
    )
    op.create_index(
        "ix_extracted_tasks_user_status",
        "extracted_tasks",
        ["user_id", "status"],
        unique=False,
    )

    op.create_table(
        "extracted_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=True),
        sa.Column("message_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("location", sa.String(length=500), nullable=True),
        sa.Column("attendees", sa.JSON(), nullable=True),
        sa.Column("meeting_url", sa.String(length=1000), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="candidate"),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="model"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_extracted_events_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["email_messages.id"],
            name="fk_extracted_events_message_id_email_messages",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_extracted_events"),
    )
    op.create_index(
        "ix_extracted_events_user_status",
        "extracted_events",
        ["user_id", "status"],
        unique=False,
    )

    op.create_table(
        "model_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("base_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("encrypted_api_key", sa.Text(), nullable=False),
        sa.Column("model_allowlist", sa.JSON(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_model_credentials_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_model_credentials"),
    )
    op.create_index(
        "ix_model_credentials_user_id", "model_credentials", ["user_id"], unique=False
    )

    op.create_table(
        "user_model_settings",
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("preferred_credential_id", sa.String(length=36), nullable=True),
        sa.Column("preferred_model", sa.String(length=128), nullable=True),
        sa.Column("use_byok", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_user_model_settings_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_user_model_settings"),
    )


def downgrade() -> None:
    op.drop_table("user_model_settings")
    op.drop_table("model_credentials")
    op.drop_table("extracted_events")
    op.drop_table("extracted_tasks")
    op.drop_table("notifications")
    op.drop_table("rule_runs")
    op.drop_table("automation_rules")
    op.drop_table("outbox")
    op.drop_table("email_drafts")
    for column in (
        "mailbox_sync_count",
        "storage_gb_days",
        "embedding_tokens",
        "tool_calls",
        "ocr_pages",
        "credential_id",
        "model_source",
        "provider",
    ):
        op.drop_column("usage_ledger", column)
    for column in ("extracted_at", "extraction_error", "page_count", "content"):
        op.drop_column("attachments", column)
