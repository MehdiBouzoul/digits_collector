from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.models.digit_sample import DigitSample
from app.services.digit_selector import RandomDigitSelector, select_balanced_digit


def test_random_digit_selector_range() -> None:
    selector = RandomDigitSelector()
    digits = {selector.next_digit() for _ in range(200)}
    assert digits.issubset(set(range(10)))
    assert len(digits) > 1


def test_balanced_digit_selector_prioritizes_underrepresented_digit() -> None:
    counts = {digit: 5 for digit in range(10)}
    counts[3] = 1
    assert select_balanced_digit(counts) == 3


def test_balanced_digit_selector_produces_even_non_sequential_distribution() -> None:
    counts = {digit: 0 for digit in range(10)}
    sequence: list[int] = []
    prev: int | None = None

    for _ in range(30):
        chosen = select_balanced_digit(counts, exclude_digit=prev)
        assert chosen != prev
        counts[chosen] += 1
        sequence.append(chosen)
        prev = chosen

    assert all(count == 3 for count in counts.values())
    assert sequence[:10] != list(range(10))


def test_next_digit_endpoint(client: TestClient) -> None:
    for _ in range(20):
        response = client.get("/api/digits/next")
        assert response.status_code == 200
        payload = response.json()
        assert "digit" in payload
        assert isinstance(payload["digit"], int)
        assert 0 <= payload["digit"] <= 9


def test_next_digit_endpoint_balances_db_counts(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    with db_session_factory() as session:
        for digit in range(10):
            if digit == 6:
                continue
            session.add(
                DigitSample(
                    id=uuid4(),
                    label=digit,
                    image_path=f"samples/{digit}.png",
                    image_format="png",
                    width=100,
                    height=100,
                    status="collected",
                )
            )
        session.commit()

    response = client.get("/api/digits/next")
    assert response.status_code == 200
    assert response.json()["digit"] == 6


def test_next_digit_falls_back_when_db_unavailable(client: TestClient) -> None:
    class FailingSession:
        def execute(self, *_args, **_kwargs):
            raise SQLAlchemyError("connection failed")

    client.app.dependency_overrides[get_db] = lambda: FailingSession()
    response = client.get("/api/digits/next")
    assert response.status_code == 200
    assert 0 <= response.json()["digit"] <= 9
