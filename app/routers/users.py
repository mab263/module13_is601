"""User registration and login endpoints."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import LoginResponse, UserCreate, UserLogin, UserRead
from app.user_service import authenticate, create_user

router = APIRouter(prefix="/users", tags=["users"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(data: UserCreate, db: Session = Depends(get_db)):
    """Create a user. The password is hashed before it is stored."""
    return create_user(db, data.username, data.email, data.password)


@router.post("/login", response_model=LoginResponse)
def login(data: UserLogin, db: Session = Depends(get_db)):
    """Check the credentials. Wrong passwords and unknown users get the same response."""
    user = authenticate(db, data.username, data.password)
    return LoginResponse(message="Login successful", user=UserRead.model_validate(user))
