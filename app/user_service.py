"""User logic shared by the /users routes and the /register and /login routes."""

import re

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User
from app.security import hash_password, verify_password

# Checked when the user doesn't exist, so a missing user takes about as long as a wrong password.
_DUMMY_HASH = hash_password("not-a-real-password")


def create_user(db: Session, username: str, email: str, password: str) -> User:
    """Store a new user with a hashed password, or raise a 409 if the name or email is taken."""
    existing = db.scalars(
        select(User).where(or_(User.username == username, User.email == email))
    ).first()
    if existing is not None:  # LBYL: look for a duplicate before inserting
        field = "Username" if existing.username == username else "Email"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{field} already registered",
        )

    user = User(username=username, email=email, password_hash=hash_password(password))
    db.add(user)
    try:  # EAFP: two requests can race past the check above, so the database has the last word
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already registered",
        ) from None
    db.refresh(user)
    return user


def authenticate(db: Session, identifier: str, password: str) -> User:
    """Return the user if the username or email and password match, otherwise raise a 401.

    Wrong passwords and unknown users get the same response.
    """
    user = db.scalars(
        select(User).where(or_(User.username == identifier, User.email == identifier.lower()))
    ).first()
    # Always run one bcrypt check, so response time doesn't reveal whether the user exists.
    password_ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    return user


def generate_username(db: Session, email: str) -> str:
    """Derive a unique username from the part of the email before the @."""
    base = re.sub(r"[^A-Za-z0-9_]", "_", email.split("@")[0])[:40]
    if len(base) < 3:
        base = f"{base}user"
    candidate, number = base, 1
    while db.scalar(select(User.id).where(User.username == candidate)) is not None:
        number += 1
        candidate = f"{base}{number}"
    return candidate
