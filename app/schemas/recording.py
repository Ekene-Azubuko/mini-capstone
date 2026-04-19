"""Recording schemas."""

from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import TimestampedSchema


class RecordingCreate(BaseModel):
    session_id: UUID
    prompt_id: str | None = None
    prompt_text: str | None = None
    prompt_type: str
    device_type: str | None = None
    environment_type: str | None = None
    human_transcript: str | None = None


class RecordingRead(TimestampedSchema):
    user_id: UUID
    session_id: UUID
    prompt_id: str | None
    audio_uri: str
    prompt_text: str | None
    prompt_type: str
    device_type: str | None
    environment_type: str | None
    sample_rate: int
    duration_seconds: float
    human_transcript: str | None
    normalized_transcript: str | None
    qa_transcript: str | None
    quality_score: float | None
    prompt_match_score: float | None
    review_status: str
    accepted_for_training: bool
    rejection_reason: str | None
    split: str
