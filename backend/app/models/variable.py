from uuid import UUID

from sqlalchemy import Boolean, Index, String, Text, UniqueConstraint, Uuid, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import VariableScope


class Variable(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "variables"

    scope_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default=VariableScope.PROJECT
    )
    scope_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    is_secret: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    remark: Mapped[str | None] = mapped_column(String(255))

    __table_args__ = (
        UniqueConstraint("scope_type", "scope_id", "key"),
        Index("idx_variables_scope", "scope_type", "scope_id"),
    )
