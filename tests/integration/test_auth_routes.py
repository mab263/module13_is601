from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import select

from app.auth import create_access_token, decode_access_token
from app.models import User

SECRET = "test-secret-key-for-the-integration-tests-0123456789"
VALID = {"email": "alice@example.com", "password": "secret123"}


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", SECRET)


def register(api_client, **overrides):
    return api_client.post("/register", json={**VALID, **overrides})


def login(api_client, **body):
    return api_client.post("/login", json=body)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def stored_users(db_session):
    """Read the users straight from the database, bypassing the API."""
    db_session.expire_all()
    return db_session.scalars(select(User).order_by(User.id)).all()


def forge(sub, key=SECRET, minutes=5):
    payload = {"sub": str(sub), "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    return jwt.encode(payload, key, algorithm="HS256")


# ---- /register -------------------------------------------------------------


def test_register_returns_a_token_and_the_user(api_client):
    response = register(api_client)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"access_token", "token_type", "user"}
    assert body["token_type"] == "bearer"
    assert set(body["user"]) == {"id", "username", "email", "created_at"}
    assert decode_access_token(body["access_token"]) == body["user"]["id"]


def test_register_stores_a_hashed_password(api_client, db_session):
    response = register(api_client)
    (user,) = stored_users(db_session)
    assert user.email == "alice@example.com"
    assert user.password_hash.startswith("$2")
    assert "secret123" not in user.password_hash
    assert "secret123" not in response.text
    assert "password_hash" not in response.text


@pytest.mark.parametrize(
    "email, expected",
    [
        ("alice@example.com", "alice"),
        ("first.last+tag@example.com", "first_last_tag"),
        ("al@example.com", "aluser"),
        ("Bob@Example.COM", "bob"),
    ],
)
def test_the_username_is_derived_from_the_email(api_client, email, expected):
    assert register(api_client, email=email).json()["user"]["username"] == expected


def test_a_long_email_gives_a_username_that_fits(api_client):
    response = register(api_client, email=f"{'a' * 60}@example.com")
    assert response.status_code == 201
    assert response.json()["user"]["username"] == "a" * 40


def test_derived_usernames_stay_unique(api_client):
    emails = ["alice@example.com", "alice@other.org", "alice@third.net"]
    names = [register(api_client, email=email).json()["user"]["username"] for email in emails]
    assert names == ["alice", "alice2", "alice3"]


def test_an_explicit_username_is_used(api_client):
    response = register(api_client, username="alice_w")
    assert response.json()["user"]["username"] == "alice_w"


def test_a_duplicate_email_is_rejected(api_client, db_session):
    register(api_client)
    response = register(api_client, email="ALICE@Example.COM")
    assert response.status_code == 409
    assert "Email already registered" in response.text
    assert len(stored_users(db_session)) == 1


def test_a_duplicate_username_is_rejected(api_client, db_session):
    register(api_client, username="alice_w")
    response = register(api_client, email="other@example.com", username="alice_w")
    assert response.status_code == 409
    assert "Username already registered" in response.text
    assert len(stored_users(db_session)) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": "secret123"},
        {"email": "alice@", "password": "secret123"},
        {"email": "alice@example.com", "password": "short1"},
        {"email": "alice@example.com", "password": "a" * 73},
        {"email": "alice@example.com", "password": "secret123", "username": "ab"},
        {"email": "alice@example.com", "password": "secret123", "username": "bad name"},
        {"email": "alice@example.com"},
        {"password": "secret123"},
        {},
    ],
)
def test_invalid_registrations_are_rejected(api_client, db_session, validation_status, body):
    assert api_client.post("/register", json=body).status_code == validation_status
    assert stored_users(db_session) == []


# ---- /login ----------------------------------------------------------------


def test_login_with_an_email_returns_a_token(api_client):
    registered = register(api_client).json()
    response = login(api_client, **VALID)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["id"] == registered["user"]["id"]
    assert decode_access_token(body["access_token"]) == registered["user"]["id"]


def test_login_with_a_username_returns_a_token(api_client):
    registered = register(api_client).json()
    response = login(api_client, username="alice", password="secret123")
    assert response.status_code == 200
    assert response.json()["user"]["id"] == registered["user"]["id"]


def test_the_email_is_not_case_sensitive_when_logging_in(api_client):
    register(api_client)
    assert login(api_client, email="ALICE@Example.COM", password="secret123").status_code == 200


def test_each_user_gets_their_own_token(api_client):
    alice = register(api_client).json()
    bob = register(api_client, email="bob@example.com", password="another-pass1").json()
    response = login(api_client, email="bob@example.com", password="another-pass1")
    token_user_id = decode_access_token(response.json()["access_token"])
    assert token_user_id == bob["user"]["id"] != alice["user"]["id"]


@pytest.mark.parametrize("password", ["wrong-password", "Secret123", "secret123 ", "a" * 100])
def test_a_wrong_password_returns_401(api_client, password):
    register(api_client)
    response = login(api_client, email="alice@example.com", password=password)
    assert response.status_code == 401
    assert "Invalid username or password" in response.text
    assert "access_token" not in response.text


def test_an_unknown_user_returns_401(api_client):
    response = login(api_client, email="nobody@example.com", password="secret123")
    assert response.status_code == 401
    assert "Invalid username or password" in response.text


def test_wrong_password_and_unknown_user_look_the_same(api_client):
    register(api_client)
    wrong_password = login(api_client, email="alice@example.com", password="wrong-password")
    unknown_user = login(api_client, email="nobody@example.com", password="secret123")
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.text == unknown_user.text


@pytest.mark.parametrize(
    "body",
    [
        {"password": "secret123"},
        {"email": "alice@example.com"},
        {"email": "not-an-email", "password": "secret123"},
        {"email": "alice@example.com", "password": ""},
        {},
    ],
)
def test_invalid_login_requests_are_rejected(api_client, validation_status, body):
    register(api_client)
    assert api_client.post("/login", json=body).status_code == validation_status


# ---- /me and tokens --------------------------------------------------------


def test_a_registration_token_opens_the_protected_endpoint(api_client):
    token = register(api_client).json()["access_token"]
    response = api_client.get("/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"
    assert "password" not in response.text


def test_a_login_token_opens_the_protected_endpoint(api_client):
    register(api_client)
    token = login(api_client, **VALID).json()["access_token"]
    assert api_client.get("/me", headers=bearer(token)).json()["username"] == "alice"


def test_the_endpoint_returns_the_token_owner(api_client):
    register(api_client)
    bob = register(api_client, email="bob@example.com").json()
    response = api_client.get("/me", headers=bearer(bob["access_token"]))
    assert response.json()["id"] == bob["user"]["id"]


def test_no_token_returns_401(api_client):
    response = api_client.get("/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("header", ["Bearer ", "Bearer", "Basic abc", "abc", "Bearer not.a.token"])
def test_malformed_credentials_return_401(api_client, header):
    assert api_client.get("/me", headers={"Authorization": header}).status_code == 401


def test_an_expired_token_returns_401(api_client):
    user_id = register(api_client).json()["user"]["id"]
    token = create_access_token(user_id, timedelta(minutes=-1))
    assert api_client.get("/me", headers=bearer(token)).status_code == 401


def test_a_token_signed_with_another_key_returns_401(api_client):
    user_id = register(api_client).json()["user"]["id"]
    token = forge(user_id, key="a-different-secret-key-0123456789-abcdef")
    assert api_client.get("/me", headers=bearer(token)).status_code == 401


def test_a_tampered_token_returns_401(api_client):
    first = register(api_client).json()
    second = register(api_client, email="bob@example.com").json()
    header, _, signature = first["access_token"].split(".")
    payload = second["access_token"].split(".")[1]
    forged = f"{header}.{payload}.{signature}"
    assert api_client.get("/me", headers=bearer(forged)).status_code == 401


def test_a_token_for_a_deleted_user_returns_401(api_client, db_session):
    token = register(api_client).json()["access_token"]
    (user,) = stored_users(db_session)
    db_session.delete(user)
    db_session.commit()
    assert api_client.get("/me", headers=bearer(token)).status_code == 401


def test_a_token_for_a_user_that_never_existed_returns_401(api_client):
    assert api_client.get("/me", headers=bearer(create_access_token(999999))).status_code == 401


def test_the_auth_endpoints_and_the_bearer_scheme_are_documented(api_client):
    schema = api_client.get("/openapi.json").json()
    assert "post" in schema["paths"]["/register"]
    assert "post" in schema["paths"]["/login"]
    assert "get" in schema["paths"]["/me"]
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
