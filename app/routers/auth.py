"""Token-based authentication endpoints: register, login, and the current user."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_user
from app.database import get_db
from app.models import User
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserRead
from app.user_service import authenticate, create_user, generate_username

router = APIRouter(tags=["auth"])


def auth_response(user: User) -> AuthResponse:
    """Build the response that carries a fresh token and the public user details."""
    return AuthResponse(
        access_token=create_access_token(user.id),
        user=UserRead.model_validate(user),
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    """Create a user and sign them in. The username defaults to the part of the email before @."""
    username = data.username or generate_username(db, data.email)
    return auth_response(create_user(db, username, data.email, data.password))


@router.post("/login", response_model=AuthResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    """Return a token for valid credentials, or a 401 for anything else."""
    return auth_response(authenticate(db, data.identifier, data.password))


@router.get("/me", response_model=UserRead)
def read_current_user(current_user: User = Depends(get_current_user)):
    """Return the logged-in user. This is a protected endpoint."""
    return current_user
