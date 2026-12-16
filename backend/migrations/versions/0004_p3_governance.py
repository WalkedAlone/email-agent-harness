"""P3 governance: trash, deletion jobs, legal holds, tombstones and audit request id.

Revision ID: 0004_p3_governance
Revises: 0003_p2_features
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_p3_governance"
down_revision: str | None = "0003_p2_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("email_messages", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("email_messages", sa.Column("deleted_by", sa.String(length=36), nullable=True))
    op.add_column("audit_logs", sa.Column("request_id", sa.String(length=64), nullable=True))

    op.create_table(
        "deletion_jobs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("requested_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False, server_default="permanent"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name="fk_deletion_jobs_requested_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_deletion_jobs"),
    )
    op.create_index(
        "ix_deletion_jobs_status_created", "deletion_jobs", ["status", "created_at"], unique=False
    )
    op.create_index(
        "ix_deletion_jobs_target", "deletion_jobs", ["target_type", "target_id"], unique=False
    )

    op.create_table(
        "legal_holds",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column("scope", sa.JSON(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("basis", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_approval"),
        sa.Column("requested_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("release_requested_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("release_approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("release_approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("release_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name="fk_legal_holds_requested_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name="fk_legal_holds_approved_by_user_id_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_legal_holds"),
    )
    op.create_index("ix_legal_holds_target", "legal_holds", ["target_type", "target_id"], unique=False)
    op.create_index("ix_legal_holds_status", "legal_holds", ["status"], unique=False)

    op.create_table(
        "data_tombstones",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_data_tombstones"),
        sa.UniqueConstraint("target_type", "target_id", name="uq_data_tombstones_target"),
    )
    op.create_index(
        "ix_data_tombstones_deleted_at", "data_tombstones", ["deleted_at"], unique=False
    )


def downgrade() -> None:
    op.drop_table("data_tombstones")
    op.drop_table("legal_holds")
    op.drop_table("deletion_jobs")
    op.drop_column("audit_logs", "request_id")
    op.drop_column("email_messages", "deleted_by")
    op.drop_column("email_messages", "deleted_at")
