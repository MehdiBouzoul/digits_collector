from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, SmallInteger, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DigitSample(Base):
    __tablename__ = "digit_samples"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    label: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    image_path: Mapped[str] = mapped_column(Text, nullable=False)
    image_format: Mapped[str] = mapped_column(String(16), nullable=False, server_default="png", default="png")
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, server_default="collected", default="collected")
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default="pending",
        default="pending",
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(128), nullable=True)

    __table_args__ = (
        CheckConstraint("label >= 0 AND label <= 9", name="ck_digit_samples_label_range"),
        CheckConstraint("width > 0 AND height > 0", name="ck_digit_samples_positive_dimensions"),
        CheckConstraint(
            "verification_status IN ('pending', 'approved', 'rejected')",
            name="ck_digit_samples_verification_status",
        ),
        Index("ix_digit_samples_label", "label"),
        Index("ix_digit_samples_created_at", "created_at"),
        Index("ix_digit_samples_verification_status", "verification_status"),
    )
