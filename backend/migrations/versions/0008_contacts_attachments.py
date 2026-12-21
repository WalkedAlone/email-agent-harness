"""Contacts, sender groups, draft attachments and bulk send fields.

Revision ID: 0008_contacts_attachments
Revises: 0007_calibration_memory
Create Date: 2026-12-21
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_contacts_attachments"
down_revision: str | None = "0007_calibration_memory"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "contact_groups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_contact_groups_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_contact_groups"),
        sa.UniqueConstraint("user_id", "name", name="uq_contact_groups_user_name"),
    )
    op.create_index(
        "ix_contact_groups_user_updated",
        "contact_groups",
        ["user_id", "updated_at"],
        unique=False,
    )
    op.create_table(
        "email_contacts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("email_address", sa.String(length=320), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_email_contacts_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_email_contacts"),
        sa.UniqueConstraint("user_id", "email_address", name="uq_email_contacts_user_email"),
    )
    op.create_index(
        "ix_email_contacts_user_updated",
        "email_contacts",
        ["user_id", "updated_at"],
        unique=False,
    )
    op.create_table(
        "contact_group_members",
        sa.Column("contact_id", sa.String(length=36), nullable=False),
        sa.Column("group_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["contact_id"],
            ["email_contacts.id"],
            name="fk_contact_group_members_contact_id_email_contacts",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["contact_groups.id"],
            name="fk_contact_group_members_group_id_contact_groups",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("contact_id", "group_id", name="pk_contact_group_members"),
    )
    op.create_index(
        "ix_contact_group_members_group_id",
        "contact_group_members",
        ["group_id"],
        unique=False,
    )
    op.create_table(
        "draft_attachments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("draft_id", sa.String(length=36), nullable=False),
        sa.Column("filename", sa.String(length=500), nullable=False, server_default=""),
        sa.Column(
            "mime_type",
            sa.String(length=255),
            nullable=False,
            server_default="application/octet-stream",
        ),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sha256", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_draft_attachments_user_id_users",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["draft_id"],
            ["email_drafts.id"],
            name="fk_draft_attachments_draft_id_email_drafts",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_draft_attachments"),
    )
    op.create_index(
        "ix_draft_attachments_draft_id",
        "draft_attachments",
        ["draft_id"],
        unique=False,
    )
    op.add_column(
        "email_drafts",
        sa.Column("send_mode", sa.String(length=16), nullable=False, server_default="single"),
    )
    op.add_column("outbox", sa.Column("recipient_address", sa.String(length=320), nullable=True))


def downgrade() -> None:
    op.drop_column("outbox", "recipient_address")
    op.drop_column("email_drafts", "send_mode")
    op.drop_index("ix_draft_attachments_draft_id", table_name="draft_attachments")
    op.drop_table("draft_attachments")
    op.drop_index("ix_contact_group_members_group_id", table_name="contact_group_members")
    op.drop_table("contact_group_members")
    op.drop_index("ix_email_contacts_user_updated", table_name="email_contacts")
    op.drop_table("email_contacts")
    op.drop_index("ix_contact_groups_user_updated", table_name="contact_groups")
    op.drop_table("contact_groups")
