from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class VerificationDecision(Base):
    """Audit log preserving human verification decisions for collected digit samples."""

    __tablename__ = "verification_decisions"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    sample_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("digit_samples.id", ondelete="CASCADE"),
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    reviewer_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "decision IN ('approved', 'rejected')",
            name="ck_verification_decisions_decision",
        ),
        Index("ix_verification_decisions_sample_id", "sample_id"),
        Index("ix_verification_decisions_created_at", "created_at"),
    )
