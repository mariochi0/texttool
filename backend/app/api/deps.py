from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.enums import UserStatus
from app.models.user import User

__all__ = [
    "get_current_admin",
    "get_current_user",
    "get_db",
    "not_implemented",
]

bearer_scheme = HTTPBearer(auto_error=False)


def not_implemented(feature: str) -> NoReturn:
    raise HTTPException(status_code=501, detail=f"{feature} is not implemented yet")


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(401, "UNAUTHENTICATED", "请先登录")

    user_id = decode_access_token(credentials.credentials)
    try:
        uid = UUID(user_id)
    except ValueError as exc:
        raise AppError(401, "UNAUTHENTICATED", "无效的访问令牌") from exc

    user = await db.get(User, uid)
    if user is None:
        raise AppError(401, "UNAUTHENTICATED", "用户不存在")
    if user.status != UserStatus.ACTIVE:
        raise AppError(403, "FORBIDDEN", "用户已被禁用")
    return user


async def get_current_admin(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    if not user.is_admin:
        raise AppError(403, "FORBIDDEN", "需要管理员权限")
    return user


async def get_user_by_id(user_id: UUID, db: AsyncSession) -> User | None:
    return await db.scalar(select(User).where(User.id == user_id))
