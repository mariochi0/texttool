from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

AiProvider = Literal["internal", "openai_compatible"]
CasePriority = Literal["P0", "P1", "P2", "P3"]


class AiConfigUpdate(BaseModel):
    provider: AiProvider = "internal"
    base_url: str = Field(default="", max_length=512)
    model: str = Field(min_length=1, max_length=128)
    api_key: str | None = Field(default=None, max_length=512)
    enabled: bool = False
    params_json: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_provider(self) -> "AiConfigUpdate":
        self.base_url = self.base_url.strip().rstrip("/")
        if self.provider == "openai_compatible" and not self.base_url:
            raise ValueError("openai_compatible 需要填写 base_url")
        if self.provider == "openai_compatible" and not self.model.strip():
            raise ValueError("openai_compatible 需要填写模型名称")
        self.model = self.model.strip()
        return self


class AiConfigOut(BaseModel):
    provider: str
    base_url: str
    model: str
    api_key_set: bool = False
    api_key_masked: str | None = None
    enabled: bool
    params_json: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime | None = None


class CaseDraftRequest(BaseModel):
    api_definition_ids: list[UUID] = Field(min_length=1, max_length=20)
    count_per_api: int = Field(default=2, ge=1, le=5)
    instructions: str | None = Field(default=None, max_length=2000)


class StepDraftRequest(BaseModel):
    description: str = Field(min_length=1, max_length=4000)
    api_definition_ids: list[UUID] = Field(default_factory=list, max_length=20)


class TriageRequest(BaseModel):
    step_result_id: UUID | None = None


class SuggestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    case_id: UUID | None
    type: str
    status: str
    input_ref: dict[str, Any]
    output_json: dict[str, Any]
    rationale: str | None
    confidence: float | None
    model: str
    model_params: dict[str, Any]
    prompt_version: str
    reviewer_id: UUID | None
    reviewed_at: datetime | None
    created_by: UUID | None
    created_at: datetime
    updated_at: datetime


class SuggestionUpdate(BaseModel):
    output_json: dict[str, Any] | None = None
    rationale: str | None = Field(default=None, max_length=4000)


class CaseMeta(BaseModel):
    name: str | None = Field(default=None, max_length=255)
    module_id: UUID | None = None
    priority: CasePriority | None = None
    tags: list[str] | None = Field(default=None, max_length=10)


class SuggestionAccept(BaseModel):
    case_id: UUID | None = None
    case_meta: CaseMeta | None = None


class SuggestionReject(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class SuggestionFeedback(BaseModel):
    helpful: bool | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)
