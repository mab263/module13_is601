from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserRead


def test_register_needs_only_an_email_and_a_password():
    data = RegisterRequest(email="alice@example.com", password="secret123")
    assert data.username is None


def test_register_accepts_an_explicit_username():
    data = RegisterRequest(email="alice@example.com", password="secret123", username="alice_w")
    assert data.username == "alice_w"


def test_register_lowercases_the_email():
    assert RegisterRequest(email="Alice@Example.COM", password="secret123").email == "alice@example.com"


@pytest.mark.parametrize(
    "data",
    [
        {"email": "not-an-email", "password": "secret123"},
        {"email": "alice@", "password": "secret123"},
        {"email": "alice@example.com", "password": "short"},
        {"email": "alice@example.com", "password": "a" * 73},
        {"email": "alice@example.com", "password": "密" * 25},
        {"email": "alice@example.com", "password": "secret123", "username": "ab"},
        {"email": "alice@example.com", "password": "secret123", "username": "bad name"},
        {"email": "alice@example.com"},
        {"password": "secret123"},
        {},
    ],
)
def test_invalid_registrations_are_rejected(data):
    with pytest.raises(ValidationError):
        RegisterRequest(**data)


def test_login_with_an_email():
    login = LoginRequest(email="alice@example.com", password="secret123")
    assert login.identifier == "alice@example.com"


def test_login_with_a_username():
    assert LoginRequest(username="alice", password="secret123").identifier == "alice"


def test_the_email_wins_when_both_are_given():
    login = LoginRequest(email="alice@example.com", username="bob", password="secret123")
    assert login.identifier == "alice@example.com"


@pytest.mark.parametrize(
    "data",
    [
        {"password": "secret123"},
        {"email": "alice@example.com"},
        {"email": "not-an-email", "password": "secret123"},
        {"email": "alice@example.com", "password": ""},
        {"username": "", "password": "secret123"},
        {"username": "a" * 256, "password": "secret123"},
        {},
    ],
)
def test_invalid_logins_are_rejected(data):
    with pytest.raises(ValidationError):
        LoginRequest(**data)


def test_auth_response_defaults_to_a_bearer_token_and_hides_the_hash():
    user = UserRead.model_validate(
        SimpleNamespace(
            id=1,
            username="alice",
            email="alice@example.com",
            password_hash="$2b$12$abcdefghijklmnopqrstuv",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    )
    response = AuthResponse(access_token="abc.def.ghi", user=user)
    assert response.token_type == "bearer"
    assert set(response.model_dump()) == {"access_token", "token_type", "user"}
    assert "password" not in response.model_dump_json()
    assert "$2b$" not in response.model_dump_json()
