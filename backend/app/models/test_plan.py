from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import PlanStatus


class TestPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "test_plans"

    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    env_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("environments.id"), nullable=False
    )
    cron: Mapped[str | None] = mapped_column(String(64))
    strategy_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=PlanStatus.DRAFT, server_default="draft"
    )
    created_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))

    __table_args__ = (Index("idx_plan_project", "project_id", "status"),)


class PlanCase(Base):
    __tablename__ = "plan_cases"

    plan_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_plans.id", ondelete="CASCADE"),
        primary_key=True,
    )
    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_cases.id", ondelete="CASCADE"),
        primary_key=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
