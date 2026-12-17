"""P4 refinements: physical draft cleanup and soft-deleted extracted items.

Revision ID: 0005_p4_refinements
Revises: 0004_p3_governance
Create Date: 2026-12-17
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_p4_refinements"
down_revision: str | None = "0004_p3_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "extracted_tasks", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "extracted_events", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.alter_column(
        "outbox", "draft_id", existing_type=sa.String(length=36), nullable=True
    )
    op.drop_constraint("fk_outbox_draft_id_email_drafts", "outbox", type_="foreignkey")
    op.create_foreign_key(
        "fk_outbox_draft_id_email_drafts",
        "outbox",
        "email_drafts",
        ["draft_id"],
        ["id"],
        ondelete="SET NULL",
    )
    # Sent drafts are now physically removed; outbox history remains via SET NULL.
    op.execute("DELETE FROM email_drafts WHERE status = 'sent'")


def downgrade() -> None:
    op.execute("DELETE FROM outbox WHERE draft_id IS NULL")
    op.drop_constraint("fk_outbox_draft_id_email_drafts", "outbox", type_="foreignkey")
    op.create_foreign_key(
        "fk_outbox_draft_id_email_drafts",
        "outbox",
        "email_drafts",
        ["draft_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.alter_column(
        "outbox", "draft_id", existing_type=sa.String(length=36), nullable=False
    )
    op.drop_column("extracted_events", "deleted_at")
    op.drop_column("extracted_tasks", "deleted_at")
