"""Drop phrase-set personalization artifacts.

Revision ID: 20260417_drop_phrase_sets
Revises: 20260413_phase4_adapter_refresh
Create Date: 2026-04-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260417_drop_phrase_sets"
down_revision: str | None = "20260413_phase4_adapter_refresh"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_table(table_name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table_name)


def _has_column(table_name: str, column_name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return False
    return column_name in {column["name"] for column in inspector.get_columns(table_name)}


def upgrade() -> None:
    if _has_column("voice_profiles", "phrase_set_version"):
        op.drop_column("voice_profiles", "phrase_set_version")
    if _has_table("phrase_sets"):
        op.drop_table("phrase_sets")


def downgrade() -> None:
    if not _has_column("voice_profiles", "phrase_set_version"):
        op.add_column(
            "voice_profiles",
            sa.Column("phrase_set_version", sa.String(length=128), nullable=True),
        )
    if not _has_table("phrase_sets"):
        op.create_table(
            "phrase_sets",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
            sa.Column("version", sa.String(length=128), nullable=False),
            sa.Column("phrases", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_phrase_sets_user_id", "phrase_sets", ["user_id"])
