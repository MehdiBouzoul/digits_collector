from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models.digit_sample import DigitSample


def test_stats_empty_database(client: TestClient) -> None:
    response = client.get("/api/stats")
    assert response.status_code == 200
    assert response.json() == {"total_samples": 0, "today_samples": 0}


def test_stats_counts_total_and_today_collected_samples(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    now = datetime.now(timezone.utc)
    yesterday = now - timedelta(days=2)

    with db_session_factory() as session:
        session.add_all(
            [
                DigitSample(
                    id=uuid4(),
                    label=1,
                    image_path="samples/a.png",
                    image_format="png",
                    width=100,
                    height=100,
                    created_at=now,
                    status="collected",
                ),
                DigitSample(
                    id=uuid4(),
                    label=2,
                    image_path="samples/b.png",
                    image_format="png",
                    width=100,
                    height=100,
                    created_at=yesterday,
                    status="collected",
                ),
                DigitSample(
                    id=uuid4(),
                    label=3,
                    image_path="samples/c.png",
                    image_format="png",
                    width=100,
                    height=100,
                    created_at=now,
                    status="deleted",
                ),
            ]
        )
        session.commit()

    response = client.get("/api/stats")
    assert response.status_code == 200
    assert response.json() == {"total_samples": 2, "today_samples": 1}
