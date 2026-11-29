import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import app
from db.database import SessionLocal
from db.models import User

client = TestClient(app)


@pytest.fixture
def test_email():
    email = f"test-{uuid.uuid4().hex[:10]}@example.com"
    yield email

    db = SessionLocal()
    try:
        db.query(User).filter(User.email == email).delete()
        db.commit()
    finally:
        db.close()


def _fake_google(email, verified=True):
    return {"email": email, "email_verified": verified}


# ---------- password auth ----------


def test_register_success(test_email):
    response = client.post(
        "/auth/register",
        json={"email": test_email, "password": "testpass123"},
    )
    assert response.status_code == 200
    body = response.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


def test_register_duplicate_email_fails(test_email):
    client.post(
        "/auth/register",
        json={"email": test_email, "password": "testpass123"},
    )
    response = client.post(
        "/auth/register",
        json={"email": test_email, "password": "differentpass"},
    )
    assert response.status_code == 400


def test_login_success(test_email):
    client.post(
        "/auth/register",
        json={"email": test_email, "password": "testpass123"},
    )
    response = client.post(
        "/auth/login",
        json={"email": test_email, "password": "testpass123"},
    )
    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_wrong_password_fails(test_email):
    client.post(
        "/auth/register",
        json={"email": test_email, "password": "testpass123"},
    )
    response = client.post(
        "/auth/login",
        json={"email": test_email, "password": "wrongpassword"},
    )
    assert response.status_code == 401


def test_login_nonexistent_user_fails():
    response = client.post(
        "/auth/login",
        json={"email": "does-not-exist@example.com", "password": "whatever"},
    )
    assert response.status_code == 401


def test_email_is_case_insensitive(test_email):
    client.post(
        "/auth/register",
        json={"email": test_email, "password": "testpass123"},
    )
    response = client.post(
        "/auth/login",
        json={"email": test_email.upper(), "password": "testpass123"},
    )
    assert response.status_code == 200


# ---------- protected routes ----------


def test_protected_route_requires_token():
    response = client.get("/me")
    assert response.status_code in (401, 403)


def test_protected_route_with_valid_token(test_email):
    register_response = client.post(
        "/auth/register",
        json={"email": test_email, "password": "testpass123"},
    )
    token = register_response.json()["access_token"]

    response = client.get(
        "/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["email"] == test_email


def test_protected_route_with_invalid_token():
    response = client.get(
        "/me",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert response.status_code == 401


# ---------- password hashing ----------


def test_register_rejects_password_over_72_bytes(test_email):
    response = client.post(
        "/auth/register",
        json={"email": test_email, "password": "a" * 73},
    )
    assert response.status_code == 422


def test_legacy_passlib_hash_still_verifies():
    from auth.security import verify_password

    legacy_hash = "$2b$12$JD6bZ6ZUZ7o2fR2vDEk58e04rbzpi1yjd57qQl3HC2YkLBH8ayLCa"
    assert verify_password("testpass123", legacy_hash)
    assert not verify_password("wrongpass", legacy_hash)


# ---------- Google auth (sign-up and login share one endpoint) ----------


def test_google_signup_creates_user_and_returns_token(test_email):
    with (
        patch("auth.routes.GOOGLE_CLIENT_ID", "test-client-id"),
        patch(
            "auth.routes.google_id_token.verify_oauth2_token",
            return_value=_fake_google(test_email),
        ),
    ):
        response = client.post("/auth/google", json={"credential": "fake"})
    assert response.status_code == 200
    token = response.json()["access_token"]

    me = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == test_email


def test_google_second_login_reuses_same_account(test_email):
    with (
        patch("auth.routes.GOOGLE_CLIENT_ID", "test-client-id"),
        patch(
            "auth.routes.google_id_token.verify_oauth2_token",
            return_value=_fake_google(test_email),
        ),
    ):
        first = client.post("/auth/google", json={"credential": "fake"})
        second = client.post("/auth/google", json={"credential": "fake"})
    assert first.status_code == 200
    assert second.status_code == 200

    db = SessionLocal()
    try:
        assert db.query(User).filter(User.email == test_email).count() == 1
    finally:
        db.close()


def test_google_unverified_email_rejected(test_email):
    with (
        patch("auth.routes.GOOGLE_CLIENT_ID", "test-client-id"),
        patch(
            "auth.routes.google_id_token.verify_oauth2_token",
            return_value=_fake_google(test_email, verified=False),
        ),
    ):
        response = client.post("/auth/google", json={"credential": "fake"})
    assert response.status_code == 401


def test_google_invalid_credential_rejected():
    with (
        patch("auth.routes.GOOGLE_CLIENT_ID", "test-client-id"),
        patch(
            "auth.routes.google_id_token.verify_oauth2_token",
            side_effect=ValueError("bad token"),
        ),
    ):
        response = client.post("/auth/google", json={"credential": "fake"})
    assert response.status_code == 401


def test_google_only_account_cannot_password_login(test_email):
    with (
        patch("auth.routes.GOOGLE_CLIENT_ID", "test-client-id"),
        patch(
            "auth.routes.google_id_token.verify_oauth2_token",
            return_value=_fake_google(test_email),
        ),
    ):
        client.post("/auth/google", json={"credential": "fake"})

    response = client.post(
        "/auth/login",
        json={"email": test_email, "password": "anything123"},
    )
    assert response.status_code == 401
