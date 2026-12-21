"""Chat file library and referenced files in conversation messages.

Revision ID: 0009_chat_files
Revises: 0008_contacts_attachments
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_chat_files"
down_revision: str | None = "0008_contacts_attachments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "chat_files",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("filename", sa.String(length=500), nullable=False, server_default=""),
        sa.Column(
            "mime_type",
            sa.String(length=255),
            nullable=False,
            server_default="application/octet-stream",
        ),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sha256", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("content", sa.LargeBinary(), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("extraction_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("extraction_error", sa.Text(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="upload"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_chat_files_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chat_files"),
    )
    op.create_index(
        "ix_chat_files_user_updated",
        "chat_files",
        ["user_id", "updated_at"],
        unique=False,
    )
    op.add_column("chat_messages", sa.Column("referenced_file_ids", sa.JSON(), nullable=True))
    op.add_column("chat_messages", sa.Column("referenced_files", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_messages", "referenced_files")
    op.drop_column("chat_messages", "referenced_file_ids")
    op.drop_index("ix_chat_files_user_updated", table_name="chat_files")
    op.drop_table("chat_files")
