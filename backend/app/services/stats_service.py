from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.models.digit_sample import DigitSample


@dataclass(frozen=True)
class CommunityStats:
    total_samples: int
    today_samples: int


def get_community_stats(db: Session) -> CommunityStats:
    """Return total collected samples and samples collected since 00:00 UTC today."""
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    stmt = select(
        func.count(case((DigitSample.status == "collected", 1))).label("total_samples"),
        func.count(
            case((and_(DigitSample.status == "collected", DigitSample.created_at >= today_start), 1))
        ).label("today_samples"),
    )
    row = db.execute(stmt).one()
    return CommunityStats(
        total_samples=int(row.total_samples or 0),
        today_samples=int(row.today_samples or 0),
    )
