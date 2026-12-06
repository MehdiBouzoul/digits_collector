from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from typing import Literal, TypeVar
from uuid import UUID, uuid4

from sqlalchemy import and_, case, func, select, update
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.digit_sample import DigitSample
from app.models.verification_decision import VerificationDecision

logger = logging.getLogger(__name__)

T = TypeVar("T")


class SampleNotFoundError(Exception):
    """Raised when a target digit sample does not exist."""


class SampleAlreadyReviewedError(Exception):
    """Raised when a sample has already been approved or rejected."""

    def __init__(self, sample_id: UUID, current_status: str) -> None:
        self.sample_id = sample_id
        self.current_status = current_status
        super().__init__(f"Sample has already been {current_status}.")


class VerificationPersistenceError(Exception):
    """Raised when reading or saving verification state fails."""


@dataclass(frozen=True)
class VerificationResult:
    id: UUID
    label: int
    verification_status: Literal["approved", "rejected"]
    verified_at: datetime
    verified_by: str | None


@dataclass(frozen=True)
class VerificationStats:
    total_samples: int
    pending_samples: int
    approved_samples: int
    rejected_samples: int


def normalize_reviewer_id(reviewer_id: str | None) -> str | None:
    if reviewer_id is None:
        return None
    cleaned = reviewer_id.strip()
    if not cleaned:
        return None
    return cleaned[:128]


class VerificationService:
    """Handles pending sample retrieval and concurrency-safe manual verification decisions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _run_with_reconnect_retry(self, operation: Callable[[], T]) -> T:
        try:
            return operation()
        except OperationalError:
            # Retry once on a fresh pooled connection if PgBouncer closed an idle socket.
            self.db.rollback()
            return operation()

    def get_next_pending_sample(self) -> DigitSample | None:
        stmt = (
            select(DigitSample)
            .where(
                DigitSample.status == "collected",
                DigitSample.verification_status == "pending",
            )
            .order_by(func.random())
            .limit(1)
        )
        try:
            return self._run_with_reconnect_retry(lambda: self.db.scalar(stmt))
        except SQLAlchemyError as exc:
            logger.exception("Failed to fetch next pending sample")
            raise VerificationPersistenceError("Failed to fetch pending sample.") from exc

    def get_sample(self, sample_id: UUID) -> DigitSample | None:
        stmt = select(DigitSample).where(
            DigitSample.id == sample_id,
            DigitSample.status == "collected",
        )
        try:
            return self._run_with_reconnect_retry(lambda: self.db.scalar(stmt))
        except SQLAlchemyError as exc:
            logger.exception("Failed to fetch sample %s", sample_id)
            raise VerificationPersistenceError("Failed to fetch sample.") from exc

    def get_stats(self) -> VerificationStats:
        stmt = select(
            func.count(case((DigitSample.status == "collected", 1))).label("total_samples"),
            func.count(
                case(
                    (
                        and_(
                            DigitSample.status == "collected",
                            DigitSample.verification_status == "pending",
                        ),
                        1,
                    )
                )
            ).label("pending_samples"),
            func.count(
                case(
                    (
                        and_(
                            DigitSample.status == "collected",
                            DigitSample.verification_status == "approved",
                        ),
                        1,
                    )
                )
            ).label("approved_samples"),
            func.count(
                case(
                    (
                        and_(
                            DigitSample.status == "collected",
                            DigitSample.verification_status == "rejected",
                        ),
                        1,
                    )
                )
            ).label("rejected_samples"),
        )
        try:
            row = self._run_with_reconnect_retry(lambda: self.db.execute(stmt).one())
        except SQLAlchemyError as exc:
            logger.exception("Failed to fetch verification stats")
            raise VerificationPersistenceError("Failed to fetch verification stats.") from exc

        return VerificationStats(
            total_samples=int(row.total_samples or 0),
            pending_samples=int(row.pending_samples or 0),
            approved_samples=int(row.approved_samples or 0),
            rejected_samples=int(row.rejected_samples or 0),
        )

    def submit_decision(
        self,
        sample_id: UUID,
        decision: Literal["approved", "rejected"],
        reviewer_id: str | None = None,
    ) -> VerificationResult:
        normalized_reviewer = normalize_reviewer_id(reviewer_id)
        now = datetime.now(timezone.utc)

        # Conditional update guarantees at most one reviewer transitions a sample out of 'pending'.
        update_stmt = (
            update(DigitSample)
            .where(
                DigitSample.id == sample_id,
                DigitSample.status == "collected",
                DigitSample.verification_status == "pending",
            )
            .values(
                verification_status=decision,
                verified_at=now,
                verified_by=normalized_reviewer,
            )
            .returning(
                DigitSample.id,
                DigitSample.label,
                DigitSample.verification_status,
                DigitSample.verified_at,
                DigitSample.verified_by,
            )
        )

        try:
            updated_row = self._run_with_reconnect_retry(lambda: self.db.execute(update_stmt).first())
            if updated_row is None:
                existing = self.db.execute(
                    select(DigitSample.status, DigitSample.verification_status).where(
                        DigitSample.id == sample_id
                    )
                ).first()
                if existing is None or existing.status != "collected":
                    raise SampleNotFoundError(f"Sample {sample_id} not found.")
                raise SampleAlreadyReviewedError(sample_id, existing.verification_status)

            self.db.add(
                VerificationDecision(
                    id=uuid4(),
                    sample_id=sample_id,
                    decision=decision,
                    reviewer_id=normalized_reviewer,
                    created_at=now,
                )
            )
            self.db.commit()
        except (SampleNotFoundError, SampleAlreadyReviewedError):
            self.db.rollback()
            raise
        except SQLAlchemyError as exc:
            self.db.rollback()
            logger.exception("Failed to save verification decision for sample %s", sample_id)
            raise VerificationPersistenceError("Failed to save verification decision.") from exc

        return VerificationResult(
            id=updated_row.id,
            label=int(updated_row.label),
            verification_status=decision,
            verified_at=updated_row.verified_at or now,
            verified_by=updated_row.verified_by,
        )
