from typing import Any

from pydantic import BaseModel


class ApiResponse[T](BaseModel):
    code: str = "OK"
    message: str = "success"
    data: T | None = None
    request_id: str | None = None


class PageData[T](BaseModel):
    items: list[T]
    page: int = 1
    page_size: int = 20
    total: int = 0


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None
    request_id: str | None = None


def ok(data: Any = None, request_id: str | None = None) -> dict[str, Any]:
    return {
        "code": "OK",
        "message": "success",
        "data": data,
        "request_id": request_id,
    }
