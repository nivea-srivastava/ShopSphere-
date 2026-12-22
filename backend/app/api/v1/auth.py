from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import AppException
from app.core.security import create_token, hash_password, verify_password
from app.db.session import get_db
from app.models import User, UserRole

router = APIRouter(prefix="/auth", tags=["Authentication"])


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.CUSTOMER


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    user: UserOut


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.lower().strip()
    exists = (await db.execute(select(User).where(User.email == email_norm))).scalar_one_or_none()
    if exists:
        raise AppException(
            status.HTTP_409_CONFLICT, "Email Taken", "An account with this email already exists."
        )

    role = (
        payload.role if payload.role in (UserRole.CUSTOMER, UserRole.VENDOR) else UserRole.CUSTOMER
    )
    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=role,
    )
    db.add(user)
    await db.flush()

    access, _ = create_token(user.id, "access", user.role)
    refresh, _ = create_token(user.id, "refresh", user.role)
    return AuthResponse(
        access_token=access, refresh_token=refresh, user=UserOut.model_validate(user)
    )


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> AuthResponse:
    email_norm = payload.email.lower().strip()
    user = (await db.execute(select(User).where(User.email == email_norm))).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise AppException(
            status.HTTP_401_UNAUTHORIZED, "Invalid Credentials", "Incorrect email or password."
        )

    access, _ = create_token(user.id, "access", user.role)
    refresh, _ = create_token(user.id, "refresh", user.role)
    return AuthResponse(
        access_token=access, refresh_token=refresh, user=UserOut.model_validate(user)
    )


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
