"""Initial ShopSphere schema + PostgreSQL FTS index

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-22
"""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

from app.db.base import Base
from app.models import *  # noqa: F401, F403

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "postgresql":
        op.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_products_fts ON products "
                "USING GIN (to_tsvector('english', coalesce(name, '') || ' ' || coalesce(description, '')))"
            )
        )


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
