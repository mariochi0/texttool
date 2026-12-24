from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CasePriority = Literal["P0", "P1", "P2", "P3"]
CaseType = Literal["api", "ui"]


class CaseCreate(BaseModel):
    module_id: UUID | None = None
    type: CaseType = "api"
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    priority: CasePriority = "P2"
    tags: list[str] = Field(default_factory=list, max_length=10)
    content: dict[str, Any] = Field(default_factory=lambda: {"version": 1, "steps": []})

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, value: list[str]) -> list[str]:
        result: list[str] = []
        for item in value:
            tag = item.strip()
            if tag and tag not in result:
                result.append(tag[:32])
        return result


class CaseUpdate(BaseModel):
    module_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    priority: CasePriority | None = None
    tags: list[str] | None = Field(default=None, max_length=10)

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        result: list[str] = []
        for item in value:
            tag = item.strip()
            if tag and tag not in result:
                result.append(tag[:32])
        return result


class CaseOut(BaseModel):
    id: UUID
    project_id: UUID
    module_id: UUID | None
    type: str
    name: str
    description: str | None
    priority: str
    tags: list[str]
    status: str
    source: str
    current_version_id: UUID | None
    current_version: int | None = None
    version_count: int = 0
    created_by: UUID | None
    updated_by: UUID | None
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None


class CaseDetailOut(CaseOut):
    content: dict[str, Any] | None = None


class CaseVersionCreate(BaseModel):
    base_version: int = Field(ge=1)
    change_note: str | None = Field(default=None, max_length=255)
    content: dict[str, Any]


class CaseVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    version: int
    content_json: dict[str, Any]
    change_note: str | None
    created_by: UUID | None
    created_at: datetime


class CaseRejectRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)


class DebugRequest(BaseModel):
    env_id: UUID | None = None
    base_url: str | None = Field(default=None, max_length=512)
    step_index: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _normalize_base_url(self) -> "DebugRequest":
        if self.base_url is not None:
            self.base_url = self.base_url.strip().rstrip("/")
        return self


class ExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    project_id: UUID
    case_id: UUID
    case_version_id: UUID
    env_id: UUID
    status: str
    attempt: int
    duration_ms: int | None
    stats_json: dict[str, Any]
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class StepResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    execution_id: UUID
    step_index: int
    step_type: str
    name: str | None
    status: str
    duration_ms: int | None
    request_json: Any | None
    response_json: Any | None
    assertions_json: Any | None
    extracted_json: Any | None
    error_type: str | None
    error_message: str | None
    log_text: str | None
    created_at: datetime
