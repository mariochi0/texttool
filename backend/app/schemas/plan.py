from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PlanCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    env_id: UUID | None = None
    cron: str | None = Field(default=None, max_length=64)
    strategy_json: dict[str, Any] = Field(default_factory=dict)


class PlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    env_id: UUID | None = None
    cron: str | None = Field(default=None, max_length=64)
    strategy_json: dict[str, Any] | None = None


class PlanCaseSet(BaseModel):
    case_ids: list[UUID] = Field(default_factory=list, max_length=500)


class PlanRunRequest(BaseModel):
    env_id: UUID | None = None
    case_ids: list[UUID] | None = None
    callback_url: str | None = Field(default=None, max_length=512)


class PlanCaseItem(BaseModel):
    case_id: UUID
    name: str
    type: str
    priority: str
    status: str
    module_id: UUID | None
    current_version: int | None
    sort_order: int


class PlanOut(BaseModel):
    id: UUID
    project_id: UUID
    name: str
    description: str | None
    env_id: UUID
    env_name: str | None = None
    cron: str | None
    strategy_json: dict[str, Any]
    status: str
    case_count: int = 0
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


class PlanDetailOut(PlanOut):
    cases: list[PlanCaseItem] = Field(default_factory=list)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    plan_id: UUID | None
    trigger: str
    env_id: UUID
    status: str
    stats_json: dict[str, Any]
    callback_url: str | None
    triggered_by: UUID | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class RunExecutionOut(BaseModel):
    execution_id: UUID
    case_id: UUID
    case_name: str | None
    case_version: int | None
    status: str
    duration_ms: int | None
    stats_json: dict[str, Any]
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
