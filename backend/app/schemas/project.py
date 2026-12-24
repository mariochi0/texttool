from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    key: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    key: str
    name: str
    description: str | None
    owner_id: UUID
    status: str
    created_at: datetime
    updated_at: datetime


class MemberAdd(BaseModel):
    user_id: UUID
    role: Literal["owner", "member", "viewer"] = "member"


class MemberUpdate(BaseModel):
    role: Literal["owner", "member", "viewer"]


class MemberOut(BaseModel):
    user_id: UUID
    username: str
    display_name: str
    role: str
    created_at: datetime
