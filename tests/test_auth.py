from collections.abc import Generator

from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import decode_access_token, hash_password, require_admin, verify_password
from app.db import get_db
from app.main import create_app
from app.models import User
from tests.conftest import TestSessionLocal


def test_signup_creates_student(client: TestClient, db_session: Session) -> None:
    response = client.post(
        "/auth/signup",
        json={"email": "Student@Example.com", "password": "strongpassword"},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "student@example.com"
    assert data["role"] == "student"
    assert "id" in data
    assert "created_at" in data
    assert "password_hash" not in data

    user = db_session.scalar(select(User).where(User.email == "student@example.com"))
    assert user is not None
    assert user.password_hash != "strongpassword"
    assert verify_password("strongpassword", user.password_hash)


def test_signup_duplicate_email(client: TestClient) -> None:
    first = client.post(
        "/auth/signup",
        json={"email": "alice@example.com", "password": "strongpassword"},
    )
    assert first.status_code == 201

    duplicate = client.post(
        "/auth/signup",
        json={"email": "ALICE@example.com", "password": "otherpassword"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Email already registered"}


def test_login_success(client: TestClient) -> None:
    signup_resp = client.post(
        "/auth/signup",
        json={"email": "bob@example.com", "password": "strongpassword"},
    )
    assert signup_resp.status_code == 201
    user_id = signup_resp.json()["id"]

    login_resp = client.post(
        "/auth/login",
        json={"email": "bob@example.com", "password": "strongpassword"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["token_type"] == "bearer"

    claims = decode_access_token(body["access_token"])
    assert claims["sub"] == str(user_id)
    assert claims["role"] == "student"


def test_login_wrong_password(client: TestClient) -> None:
    client.post(
        "/auth/signup",
        json={"email": "carol@example.com", "password": "correctpassword"},
    )

    response = client.post(
        "/auth/login",
        json={"email": "carol@example.com", "password": "wrongpassword"},
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}


def test_student_blocked_from_admin_route(db_session: Session) -> None:
    test_app = create_app()

    @test_app.get("/_test/admin")
    def admin_only(admin: User = Depends(require_admin)) -> dict[str, str]:
        return {"email": admin.email, "role": admin.role}

    def override_get_db() -> Generator[Session, None, None]:
        session = TestSessionLocal()
        try:
            yield session
        finally:
            session.close()

    test_app.dependency_overrides[get_db] = override_get_db

    admin_user = User(
        email="admin@example.com",
        password_hash=hash_password("adminpassword"),
        role="admin",
    )
    db_session.add(admin_user)
    db_session.commit()

    with TestClient(test_app) as test_client:
        test_client.post(
            "/auth/signup",
            json={"email": "student@example.com", "password": "studentpassword"},
        )
        student_login = test_client.post(
            "/auth/login",
            json={"email": "student@example.com", "password": "studentpassword"},
        )
        student_token = student_login.json()["access_token"]

        blocked = test_client.get(
            "/_test/admin",
            headers={"Authorization": f"Bearer {student_token}"},
        )
        assert blocked.status_code == 403
        assert blocked.json() == {"detail": "Admin privileges required"}

        admin_login = test_client.post(
            "/auth/login",
            json={"email": "admin@example.com", "password": "adminpassword"},
        )
        admin_token = admin_login.json()["access_token"]

        allowed = test_client.get(
            "/_test/admin",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert allowed.status_code == 200
        assert allowed.json() == {"email": "admin@example.com", "role": "admin"}
