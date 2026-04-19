"""Adapter and training job schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.schemas.common import ORMBaseModel, TimestampedSchema


class AdapterRead(TimestampedSchema):
    user_id: UUID
    base_model_version: str
    adapter_version: str
    adapter_uri: str | None
    adapter_type: str
    train_minutes: float
    val_wer: float | None
    test_wer: float | None
    status: str


class TrainingJobRead(ORMBaseModel):
    id: UUID
    user_id: UUID
    job_type: str
    status: str
    adapter_version: str | None = None
    dataset_snapshot_version: str | None = None
    result_payload: dict = Field(default_factory=dict)
    error_message: str | None = None
    retry_count: int = 0
    max_attempts: int = 3
    requested_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
