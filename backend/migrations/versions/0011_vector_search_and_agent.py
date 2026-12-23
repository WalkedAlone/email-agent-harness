"""Add email vector index, search history and chat agent metadata.

Revision ID: 0011_vector_search_and_agent
Revises: 0010_sent_message_links
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_vector_search_and_agent"
down_revision: str | None = "0010_sent_message_links"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "email_embeddings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("message_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("embedding", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["email_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["email_messages.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_embeddings_account_id", "email_embeddings", ["account_id"])
    op.create_index(
        "ix_email_embeddings_message_id",
        "email_embeddings",
        ["message_id"],
        unique=True,
    )

    op.create_table(
        "search_history",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("account_ids", sa.JSON(), nullable=True),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("meta", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_search_history_user_created",
        "search_history",
        ["user_id", "created_at"],
    )

    op.add_column("chat_messages", sa.Column("intent", sa.String(length=64), nullable=True))
    op.add_column("chat_messages", sa.Column("tool_calls", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_messages", "tool_calls")
    op.drop_column("chat_messages", "intent")
    op.drop_index("ix_search_history_user_created", table_name="search_history")
    op.drop_table("search_history")
    op.drop_index("ix_email_embeddings_message_id", table_name="email_embeddings")
    op.drop_index("ix_email_embeddings_account_id", table_name="email_embeddings")
    op.drop_table("email_embeddings")
