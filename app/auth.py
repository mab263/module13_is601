"""JWT creation and verification, and the dependency that finds the logged-in user."""

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User

logger = logging.getLogger(__name__)

ALGORITHM = "HS256"
DEFAULT_EXPIRE_MINUTES = 60

# Used only when JWT_SECRET_KEY is not set. It is random, so nobody can guess it,
# but it changes on every restart and logs everyone out.
_FALLBACK_SECRET = secrets.token_urlsafe(32)

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def _warn_missing_secret() -> None:
    logger.warning("JWT_SECRET_KEY is not set; using a temporary key that changes on restart")


def get_secret_key() -> str:
    """Return the signing key from JWT_SECRET_KEY, or a temporary random one."""
    secret = os.getenv("JWT_SECRET_KEY")
    if secret:
        return secret
    _warn_missing_secret()
    return _FALLBACK_SECRET


def get_expire_minutes() -> int:
    """Token lifetime from JWT_EXPIRE_MINUTES. Missing, invalid, or non-positive means the default."""
    try:
        minutes = int(os.getenv("JWT_EXPIRE_MINUTES", str(DEFAULT_EXPIRE_MINUTES)))
    except ValueError:
        return DEFAULT_EXPIRE_MINUTES
    return minutes if minutes > 0 else DEFAULT_EXPIRE_MINUTES


def create_access_token(user_id: int, expires_in: Optional[timedelta] = None) -> str:
    """Create a signed token whose subject is the user's id."""
    now = datetime.now(timezone.utc)
    lifetime = expires_in if expires_in is not None else timedelta(minutes=get_expire_minutes())
    payload = {"sub": str(user_id), "iat": now, "exp": now + lifetime}
    return jwt.encode(payload, get_secret_key(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    """Return the user id inside a valid token.

    Raises:
        jwt.InvalidTokenError: if the token is expired, tampered with, signed with another
            key, built with another algorithm, or missing its expiry or subject.
    """
    payload = jwt.decode(
        token,
        get_secret_key(),
        algorithms=[ALGORITHM],  # only HS256, so an unsigned "none" token is refused
        options={"require": ["exp", "sub"]},
    )
    try:
        return int(payload["sub"])
    except (TypeError, ValueError):
        raise jwt.InvalidTokenError("Token subject is not a user id") from None


def _not_authenticated() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI dependency: the user a request's bearer token belongs to, or a 401."""
    if credentials is None:
        raise _not_authenticated()
    try:
        user_id = decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise _not_authenticated() from None
    user = db.get(User, user_id)
    if user is None:  # the token is valid but the user has since been deleted
        raise _not_authenticated()
    return user