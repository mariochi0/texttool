from fastapi import APIRouter

from app.core.config import settings
from app.schemas.common import ok

router = APIRouter()


@router.get("/health", tags=["health"])
async def health():
    return ok(
        {
            "status": "ok",
            "service": settings.app_name,
            "version": "0.1.0",
        }
    )
