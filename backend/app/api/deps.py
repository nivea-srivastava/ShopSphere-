import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.core.security import decode_token
from app.db.session import get_db
from app.models import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not credentials:
        raise AppException(
            status.HTTP_401_UNAUTHORIZED, "Authentication Required", "Missing Bearer token."
        )
    try:
        payload = decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise AppException(
            status.HTTP_401_UNAUTHORIZED, "Invalid Token", "Token is invalid or expired."
        ) from exc

    if payload.get("type") != "access":
        raise AppException(
            status.HTTP_401_UNAUTHORIZED, "Invalid Token Type", "Expected access token."
        )

    user = await db.get(User, payload.get("sub"))
    if not user or not user.is_active:
        raise AppException(
            status.HTTP_401_UNAUTHORIZED, "Unauthorized", "User not found or inactive."
        )
    return user


def require_roles(*allowed: UserRole):
    async def _dep(user: User = Depends(get_current_user)) -> User:
        if UserRole(user.role) not in allowed:
            raise AppException(
                status.HTTP_403_FORBIDDEN,
                "Forbidden",
                f"This endpoint requires one of roles: {[r.value for r in allowed]}.",
            )
        return user

    return _dep
