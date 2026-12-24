from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType, UUIDPrimaryKeyMixin
from app.models.enums import ArtifactKind, ExecutionStatus, StepStatus, TriggerType


class TestRun(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "test_runs"

    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    plan_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_plans.id", ondelete="SET NULL")
    )
    trigger: Mapped[str] = mapped_column(
        String(16), nullable=False, default=TriggerType.MANUAL, server_default="manual"
    )
    env_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("environments.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ExecutionStatus.PENDING, server_default="pending"
    )
    stats_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    triggered_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    callback_url: Mapped[str | None] = mapped_column(String(512))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("idx_run_project_time", "project_id", "created_at"),
        Index("idx_run_plan", "plan_id", "created_at"),
    )


class Execution(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "executions"

    run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("test_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    case_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("test_cases.id"), nullable=False
    )
    case_version_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("case_versions.id"), nullable=False
    )
    env_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("environments.id"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ExecutionStatus.PENDING, server_default="pending"
    )
    attempt: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    stats_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("idx_exec_run", "run_id"),
        Index("idx_exec_case", "case_id", "created_at"),
        Index("idx_exec_status", "status"),
    )


class StepResult(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "step_results"

    execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_index: Mapped[int] = mapped_column(Integer, nullable=False)
    step_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=StepStatus.SUCCESS, server_default="success"
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    request_json: Mapped[Any | None] = mapped_column(JSONType)
    response_json: Mapped[Any | None] = mapped_column(JSONType)
    assertions_json: Mapped[Any | None] = mapped_column(JSONType)
    extracted_json: Mapped[Any | None] = mapped_column(JSONType)
    error_type: Mapped[str | None] = mapped_column(String(32))
    error_message: Mapped[str | None] = mapped_column(Text)
    log_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (Index("idx_step_exec", "execution_id", "step_index"),)


class Artifact(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "artifacts"

    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_result_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("step_results.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ArtifactKind.LOG, server_default="log"
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(128))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("idx_artifact_exec", "execution_id"),
        Index("idx_artifact_expire", "expires_at"),
    )


class DefectLink(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "defect_links"

    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    execution_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("executions.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_result_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("step_results.id", ondelete="SET NULL")
    )
    external_key: Mapped[str] = mapped_column(String(64), nullable=False)
    external_url: Mapped[str] = mapped_column(String(512), nullable=False)
    title: Mapped[str | None] = mapped_column(String(255))
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("idx_defect_exec", "execution_id"),
        Index("idx_defect_external", "project_id", "external_key"),
    )
