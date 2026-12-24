from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class EnvironmentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    base_url: str = Field(min_length=1, max_length=512)
    headers_json: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False


class EnvironmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    base_url: str | None = Field(default=None, min_length=1, max_length=512)
    headers_json: dict[str, Any] | None = None
    is_default: bool | None = None


class EnvironmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    name: str
    base_url: str
    headers_json: dict[str, Any]
    is_default: bool
    created_at: datetime
    updated_at: datetime


class VariableCreate(BaseModel):
    scope_type: Literal["global", "project", "env", "case"]
    scope_id: UUID | None = None
    key: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    value: str
    is_secret: bool = False
    remark: str | None = Field(default=None, max_length=255)


class VariableUpdate(BaseModel):
    value: str | None = None
    is_secret: bool | None = None
    remark: str | None = Field(default=None, max_length=255)


class VariableOut(BaseModel):
    id: UUID
    scope_type: str
    scope_id: UUID | None
    key: str
    value: str
    is_secret: bool
    remark: str | None
    created_at: datetime
    updated_at: datetime
