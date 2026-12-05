import secrets
from typing import Mapping, Protocol

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.digit_sample import DigitSample


class DigitSelector(Protocol):
    """Strategy interface for selecting the next digit to collect."""

    def next_digit(self, exclude_digit: int | None = None) -> int:
        """Return an integer digit in [0, 9]."""


class RandomDigitSelector:
    """Uniform random selector over digits 0-9 (used as a fallback when DB counts are unavailable)."""

    def next_digit(self, exclude_digit: int | None = None) -> int:
        candidates = [d for d in range(10) if d != exclude_digit]
        return secrets.choice(candidates or list(range(10)))


def select_balanced_digit(counts: Mapping[int, int], exclude_digit: int | None = None) -> int:
    """Pick from the least-collected digits in random order, avoiding immediate repeats when possible."""
    normalized = {digit: int(counts.get(digit, 0)) for digit in range(10)}
    min_count = min(normalized.values())

    least_represented = [digit for digit in range(10) if normalized[digit] == min_count]
    if exclude_digit is not None and len(least_represented) > 1:
        least_represented = [digit for digit in least_represented if digit != exclude_digit]
    elif exclude_digit is not None and least_represented == [exclude_digit]:
        other_counts = [normalized[digit] for digit in range(10) if digit != exclude_digit]
        next_min = min(other_counts)
        # Avoid repeating the exact same digit twice in a row unless it trails all others by >= 3.
        if next_min - min_count <= 2:
            least_represented = [
                digit for digit in range(10) if digit != exclude_digit and normalized[digit] == next_min
            ]

    return secrets.choice(least_represented)


class BalancedDigitSelector:
    """Selects underrepresented digits randomly from the lowest-count tier in Neon PostgreSQL."""

    def __init__(self, db: Session | None) -> None:
        self.db = db

    def next_digit(self, exclude_digit: int | None = None) -> int:
        if self.db is None:
            return RandomDigitSelector().next_digit(exclude_digit=exclude_digit)

        try:
            rows = self.db.execute(
                select(DigitSample.label, func.count(DigitSample.id))
                .where(DigitSample.status == "collected")
                .group_by(DigitSample.label)
            ).all()
        except SQLAlchemyError:
            return RandomDigitSelector().next_digit(exclude_digit=exclude_digit)

        counts = {int(label): int(total) for label, total in rows if 0 <= int(label) <= 9}
        return select_balanced_digit(counts, exclude_digit=exclude_digit)
