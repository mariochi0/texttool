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


class ModuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    parent_id: UUID | None = None
    sort_order: int = 0


class ModuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    parent_id: UUID | None = None
    sort_order: int | None = None


class ModuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    parent_id: UUID | None
    name: str
    sort_order: int
    created_at: datetime


class ApiDefinitionCreate(BaseModel):
    module_id: UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    method: str = Field(pattern=r"^(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)$")
    path: str = Field(min_length=1, max_length=512, pattern=r"^/.*")
    description: str | None = None
    schema_json: dict[str, Any] = Field(default_factory=dict)


class ApiDefinitionUpdate(BaseModel):
    module_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    method: str | None = Field(
        default=None, pattern=r"^(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)$"
    )
    path: str | None = Field(default=None, min_length=1, max_length=512, pattern=r"^/.*")
    description: str | None = None
    schema_json: dict[str, Any] | None = None


class ApiDefinitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    module_id: UUID | None
    name: str
    method: str
    path: str
    description: str | None
    schema_json: dict[str, Any]
    source: str
    created_at: datetime
    updated_at: datetime
