from fastapi.testclient import TestClient

from app.services.digit_selector import RandomDigitSelector


def test_random_digit_selector_range() -> None:
    selector = RandomDigitSelector()
    digits = {selector.next_digit() for _ in range(200)}
    assert digits.issubset(set(range(10)))
    assert len(digits) > 1


def test_next_digit_endpoint(client: TestClient) -> None:
    for _ in range(20):
        response = client.get("/api/digits/next")
        assert response.status_code == 200
        payload = response.json()
        assert "digit" in payload
        assert isinstance(payload["digit"], int)
        assert 0 <= payload["digit"] <= 9
