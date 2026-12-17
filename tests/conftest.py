from collections.abc import Generator
import os

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, delete
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.db import Base, get_database_url, get_db
from app.main import app
from app.models import Booking, IdempotencyKey, Resource, Slot, User


def get_test_database_url() -> str:
    """Return the SQLAlchemy URL targeting the slotsafe_test database."""
    explicit = os.getenv("TEST_DATABASE_URL")
    if explicit:
        return explicit
    return make_url(get_database_url()).set(database="slotsafe_test").render_as_string(
        hide_password=False
    )


test_engine = create_engine(get_test_database_url(), pool_pre_ping=True)
TestSessionLocal = sessionmaker(
    bind=test_engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def _truncate_tables(session: Session) -> None:
    """Remove all rows in reverse foreign-key dependency order."""
    for model in (IdempotencyKey, Booking, Slot, Resource, User):
        session.execute(delete(model))
    session.commit()


@pytest.fixture(scope="session", autouse=True)
def setup_test_database() -> Generator[None, None, None]:
    """Create all schema tables in slotsafe_test for the test session."""
    Base.metadata.drop_all(bind=test_engine)
    Base.metadata.create_all(bind=test_engine)
    try:
        yield
    finally:
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Provide a clean SQLAlchemy session connected to slotsafe_test."""
    session = TestSessionLocal()
    _truncate_tables(session)
    try:
        yield session
    finally:
        session.rollback()
        _truncate_tables(session)
        session.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to slotsafe_test."""

    def override_get_db() -> Generator[Session, None, None]:
        request_session = TestSessionLocal()
        try:
            yield request_session
        finally:
            request_session.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
