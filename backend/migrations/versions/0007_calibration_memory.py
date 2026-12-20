"""Triage calibration examples and long-term memory settings.

Revision ID: 0007_calibration_memory
Revises: 0006_chat_memory
Create Date: 2026-12-20
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_calibration_memory"
down_revision: str | None = "0006_chat_memory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "triage_examples",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("message_id", sa.String(length=36), nullable=True),
        sa.Column("scope", sa.String(length=32), nullable=False, server_default="user"),
        sa.Column("subject", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("body_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("model_category", sa.String(length=32), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name="fk_triage_examples_owner_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name="fk_triage_examples_created_by_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["email_messages.id"],
            name="fk_triage_examples_message_id_email_messages",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_triage_examples"),
    )
    op.create_index(
        "ix_triage_examples_scope_enabled",
        "triage_examples",
        ["scope", "enabled"],
        unique=False,
    )
    op.create_index(
        "ix_triage_examples_owner_user",
        "triage_examples",
        ["owner_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_triage_examples_created_by",
        "triage_examples",
        ["created_by_user_id"],
        unique=False,
    )
    op.add_column(
        "chat_memories",
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "chat_memories",
        sa.Column("scope", sa.String(length=32), nullable=False, server_default="global"),
    )


def downgrade() -> None:
    op.drop_column("chat_memories", "scope")
    op.drop_column("chat_memories", "enabled")
    op.drop_index("ix_triage_examples_created_by", table_name="triage_examples")
    op.drop_index("ix_triage_examples_owner_user", table_name="triage_examples")
    op.drop_index("ix_triage_examples_scope_enabled", table_name="triage_examples")
    op.drop_table("triage_examples")
