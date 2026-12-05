from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import get_db


def test_health_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_unavailable_on_db_error(client: TestClient) -> None:
    class FailingSession:
        def execute(self, *_args, **_kwargs):
            raise SQLAlchemyError("connection failed")

    client.app.dependency_overrides[get_db] = lambda: FailingSession()
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database unavailable"
