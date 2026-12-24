from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.case import CasePriority


class RecordingStartRequest(BaseModel):
    env_id: UUID | None = None
    base_url: str | None = Field(default=None, max_length=512)
    url: str | None = Field(default=None, max_length=1024)
    module_id: UUID | None = None


class RecordingClickRequest(BaseModel):
    x: int = Field(ge=0, le=10000)
    y: int = Field(ge=0, le=10000)


class RecordingFillRequest(BaseModel):
    x: int = Field(ge=0, le=10000)
    y: int = Field(ge=0, le=10000)
    value: str = Field(max_length=4000)


class RecordingGotoRequest(BaseModel):
    url: str = Field(min_length=1, max_length=1024)


class RecordingPressRequest(BaseModel):
    key: str = Field(min_length=1, max_length=64)


class RecordingStopRequest(BaseModel):
    create_case: bool = True
    case_name: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=1000)
    priority: CasePriority = "P2"
    module_id: UUID | None = None
