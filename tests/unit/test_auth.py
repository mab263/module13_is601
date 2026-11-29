import logging
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app import auth

SECRET = "unit-test-secret-key-0123456789-abcdefghij"


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", SECRET)
    monkeypatch.delenv("JWT_EXPIRE_MINUTES", raising=False)


def make_token(sub="1", key=SECRET, minutes=5, **claims):
    payload = {"sub": sub, "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes), **claims}
    return jwt.encode(payload, key, algorithm="HS256")


def test_a_token_round_trips_to_the_user_id():
    assert auth.decode_access_token(auth.create_access_token(42)) == 42


def test_token_claims():
    payload = jwt.decode(auth.create_access_token(42), SECRET, algorithms=["HS256"])
    assert payload["sub"] == "42"
    assert payload["exp"] - payload["iat"] == 60 * 60


def test_the_lifetime_can_be_set_with_an_environment_variable(monkeypatch):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", "5")
    payload = jwt.decode(auth.create_access_token(1), SECRET, algorithms=["HS256"])
    assert payload["exp"] - payload["iat"] == 5 * 60


@pytest.mark.parametrize("value", ["abc", "0", "-5", "", "1.5"])
def test_bad_lifetimes_fall_back_to_the_default(monkeypatch, value):
    monkeypatch.setenv("JWT_EXPIRE_MINUTES", value)
    assert auth.get_expire_minutes() == auth.DEFAULT_EXPIRE_MINUTES


def test_an_expired_token_is_rejected():
    token = auth.create_access_token(1, timedelta(minutes=-1))
    with pytest.raises(jwt.ExpiredSignatureError):
        auth.decode_access_token(token)


def test_a_token_signed_with_another_key_is_rejected():
    with pytest.raises(jwt.InvalidSignatureError):
        auth.decode_access_token(make_token(key="a-different-secret-key-0123456789-abcdef"))


def test_a_token_with_a_swapped_payload_is_rejected():
    header, _, signature = auth.create_access_token(1).split(".")
    other_payload = auth.create_access_token(2).split(".")[1]
    with pytest.raises(jwt.InvalidSignatureError):
        auth.decode_access_token(f"{header}.{other_payload}.{signature}")


def test_an_unsigned_token_is_rejected():
    unsigned = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
        None,
        algorithm="none",
    )
    with pytest.raises(jwt.InvalidTokenError):
        auth.decode_access_token(unsigned)


def test_a_token_without_an_expiry_is_rejected():
    with pytest.raises(jwt.MissingRequiredClaimError):
        auth.decode_access_token(jwt.encode({"sub": "1"}, SECRET, algorithm="HS256"))


def test_a_token_without_a_subject_is_rejected():
    token = jwt.encode(
        {"exp": datetime.now(timezone.utc) + timedelta(minutes=5)}, SECRET, algorithm="HS256"
    )
    with pytest.raises(jwt.MissingRequiredClaimError):
        auth.decode_access_token(token)


def test_a_subject_that_is_not_a_user_id_is_rejected():
    with pytest.raises(jwt.InvalidTokenError, match="user id"):
        auth.decode_access_token(make_token(sub="abc"))


@pytest.mark.parametrize("token", ["", "abc", "a.b.c", "not.a.jwt"])
def test_garbage_is_rejected(token):
    with pytest.raises(jwt.InvalidTokenError):
        auth.decode_access_token(token)


def test_the_configured_secret_is_used():
    assert auth.get_secret_key() == SECRET


def test_a_temporary_secret_is_used_and_reported_once_when_none_is_set(monkeypatch, caplog):
    monkeypatch.delenv("JWT_SECRET_KEY")
    auth._warn_missing_secret.cache_clear()
    with caplog.at_level(logging.WARNING):
        first = auth.get_secret_key()
        second = auth.get_secret_key()
    assert first == second
    assert len(first) >= 32
    assert caplog.text.count("JWT_SECRET_KEY is not set") == 1
    assert auth.decode_access_token(auth.create_access_token(5)) == 5
