"""initial schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-24
"""

from alembic import op

import app.models  # noqa: F401
from app.db.base import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Bootstrap migration: create the full schema from SQLAlchemy metadata so it
    # stays aligned with docs/data-model.md. Later changes should use explicit
    # Alembic operations.
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
