"""Add verification fields and verification_decisions audit table

Revision ID: 0002_add_verification_fields
Revises: 0001_create_digit_samples
Create Date: 2026-12-06

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0002_add_verification_fields"
down_revision: Union[str, None] = "0001_create_digit_samples"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "digit_samples",
        sa.Column("verification_status", sa.String(length=32), server_default="pending", nullable=False),
    )
    op.add_column(
        "digit_samples",
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "digit_samples",
        sa.Column("verified_by", sa.String(length=128), nullable=True),
    )
    op.create_check_constraint(
        "ck_digit_samples_verification_status",
        "digit_samples",
        "verification_status IN ('pending', 'approved', 'rejected')",
    )
    op.create_index(
        "ix_digit_samples_verification_status",
        "digit_samples",
        ["verification_status"],
        unique=False,
    )

    op.create_table(
        "verification_decisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sample_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("reviewer_id", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.CheckConstraint("decision IN ('approved', 'rejected')", name="ck_verification_decisions_decision"),
        sa.ForeignKeyConstraint(["sample_id"], ["digit_samples.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_verification_decisions_sample_id",
        "verification_decisions",
        ["sample_id"],
        unique=False,
    )
    op.create_index(
        "ix_verification_decisions_created_at",
        "verification_decisions",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_verification_decisions_created_at", table_name="verification_decisions")
    op.drop_index("ix_verification_decisions_sample_id", table_name="verification_decisions")
    op.drop_table("verification_decisions")

    op.drop_index("ix_digit_samples_verification_status", table_name="digit_samples")
    op.drop_constraint("ck_digit_samples_verification_status", "digit_samples", type_="check")
    op.drop_column("digit_samples", "verified_by")
    op.drop_column("digit_samples", "verified_at")
    op.drop_column("digit_samples", "verification_status")
