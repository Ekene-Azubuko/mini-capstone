"""Add adapter refresh tracking fields.

Revision ID: 20260413_phase4_adapter_refresh
Revises:
Create Date: 2026-04-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260413_phase4_adapter_refresh"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add_column_if_missing(table_name: str, column: sa.Column) -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return
    existing_columns = {existing["name"] for existing in inspector.get_columns(table_name)}
    if column.name not in existing_columns:
        op.add_column(table_name, column)


def _drop_column_if_exists(table_name: str, column_name: str) -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return
    existing_columns = {existing["name"] for existing in inspector.get_columns(table_name)}
    if column_name in existing_columns:
        op.drop_column(table_name, column_name)


def upgrade() -> None:
    _add_column_if_missing(
        "voice_profiles",
        sa.Column("previous_active_adapter_version", sa.String(length=128), nullable=True),
    )
    _add_column_if_missing(
        "voice_profiles",
        sa.Column("candidate_adapter_version", sa.String(length=128), nullable=True),
    )
    _add_column_if_missing(
        "voice_profiles",
        sa.Column("published_adapter_version", sa.String(length=128), nullable=True),
    )
    _add_column_if_missing(
        "voice_profiles",
        sa.Column(
            "training_status",
            sa.String(length=32),
            nullable=False,
            server_default="collecting_data",
        ),
    )
    _add_column_if_missing(
        "voice_profiles",
        sa.Column(
            "accepted_recordings_since_last_adapter_refresh",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    _add_column_if_missing(
        "voice_profiles",
        sa.Column(
            "accepted_audio_seconds_since_last_adapter_refresh",
            sa.Float(),
            nullable=False,
            server_default="0",
        ),
    )
    _add_column_if_missing(
        "voice_profiles",
        sa.Column("last_adapter_refresh_queued_at", sa.DateTime(timezone=True), nullable=True),
    )
    _add_column_if_missing(
        "voice_profiles",
        sa.Column(
            "last_adapter_refresh_completed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    _add_column_if_missing(
        "training_jobs",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    _add_column_if_missing(
        "training_jobs",
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
    )


def downgrade() -> None:
    _drop_column_if_exists("training_jobs", "max_attempts")
    _drop_column_if_exists("training_jobs", "retry_count")
    _drop_column_if_exists("voice_profiles", "last_adapter_refresh_completed_at")
    _drop_column_if_exists("voice_profiles", "last_adapter_refresh_queued_at")
    _drop_column_if_exists("voice_profiles", "accepted_audio_seconds_since_last_adapter_refresh")
    _drop_column_if_exists("voice_profiles", "accepted_recordings_since_last_adapter_refresh")
    _drop_column_if_exists("voice_profiles", "training_status")
    _drop_column_if_exists("voice_profiles", "published_adapter_version")
    _drop_column_if_exists("voice_profiles", "candidate_adapter_version")
    _drop_column_if_exists("voice_profiles", "previous_active_adapter_version")
