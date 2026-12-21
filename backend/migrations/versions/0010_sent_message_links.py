"""Link outbox records to persisted sent email messages and threads.

Revision ID: 0010_sent_message_links
Revises: 0009_chat_files
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_sent_message_links"
down_revision: str | None = "0009_chat_files"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("outbox", sa.Column("message_id", sa.String(length=36), nullable=True))
    op.add_column("outbox", sa.Column("thread_id", sa.String(length=36), nullable=True))
    op.create_foreign_key(
        "fk_outbox_message_id_email_messages",
        "outbox",
        "email_messages",
        ["message_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_outbox_thread_id_email_threads",
        "outbox",
        "email_threads",
        ["thread_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_outbox_thread_id_email_threads", "outbox", type_="foreignkey")
    op.drop_constraint("fk_outbox_message_id_email_messages", "outbox", type_="foreignkey")
    op.drop_column("outbox", "thread_id")
    op.drop_column("outbox", "message_id")
