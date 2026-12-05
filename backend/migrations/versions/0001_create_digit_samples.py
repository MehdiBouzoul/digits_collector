"""Create digit_samples table

Revision ID: 0001_create_digit_samples
Revises:
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0001_create_digit_samples"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "digit_samples",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("label", sa.SmallInteger(), nullable=False),
        sa.Column("image_path", sa.Text(), nullable=False),
        sa.Column("image_format", sa.String(length=16), server_default="png", nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), server_default="collected", nullable=False),
        sa.CheckConstraint("label >= 0 AND label <= 9", name="ck_digit_samples_label_range"),
        sa.CheckConstraint("width > 0 AND height > 0", name="ck_digit_samples_positive_dimensions"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_digit_samples_label", "digit_samples", ["label"], unique=False)
    op.create_index("ix_digit_samples_created_at", "digit_samples", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_digit_samples_created_at", table_name="digit_samples")
    op.drop_index("ix_digit_samples_label", table_name="digit_samples")
    op.drop_table("digit_samples")
