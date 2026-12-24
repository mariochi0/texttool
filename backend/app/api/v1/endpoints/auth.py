from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.enums import UserStatus
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    TokenOut,
    UserOut,
)
from app.schemas.common import ok

router = APIRouter()


@router.post("/login")
async def login(
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    user = await db.scalar(select(User).where(User.username == payload.username))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppError(401, "AUTH_INVALID_CREDENTIALS", "用户名或密码错误")
    if user.status != UserStatus.ACTIVE:
        raise AppError(403, "FORBIDDEN", "用户已被禁用")

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    token, expires_in = create_access_token(str(user.id))
    data = TokenOut(
        access_token=token,
        expires_in=expires_in,
        user=UserOut.model_validate(user),
    )
    return ok(data.model_dump(mode="json"))


@router.post("/logout")
async def logout():
    return ok(None)


@router.get("/me")
async def get_me(
    user: Annotated[User, Depends(get_current_user)],
):
    return ok(UserOut.model_validate(user).model_dump(mode="json"))


@router.post("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if not verify_password(payload.old_password, user.password_hash):
        raise AppError(400, "BAD_REQUEST", "原密码不正确")
    user.password_hash = hash_password(payload.new_password)
    await db.commit()
    return ok(None)
