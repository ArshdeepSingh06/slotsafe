from collections.abc import Generator

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db import get_db
from app.main import app


class _HealthySession:
    def execute(self, _statement: object) -> None:
        return None


class _FailingSession:
    def execute(self, _statement: object) -> None:
        raise SQLAlchemyError("connection refused")


def test_health_ok() -> None:
    def override_get_db() -> Generator[_HealthySession, None, None]:
        yield _HealthySession()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        response = client.get("/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_db_error() -> None:
    def override_get_db() -> Generator[_FailingSession, None, None]:
        yield _FailingSession()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        response = client.get("/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "Database connection failed"}
