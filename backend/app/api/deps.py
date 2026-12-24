from typing import NoReturn

from fastapi import HTTPException

from app.db.session import get_db

__all__ = ["get_db", "not_implemented"]


def not_implemented(feature: str) -> NoReturn:
    raise HTTPException(status_code=501, detail=f"{feature} is not implemented yet")
