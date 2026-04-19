"""Enrollment prompt, session, and progress schemas."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import ORMBaseModel


class PromptPackRead(ORMBaseModel):
    pack_id: str
    title: str
    description: str
    prompt_count: int
    template_count: int


class EnrollmentPromptRead(ORMBaseModel):
    prompt_id: str
    pack_id: str
    category: str
    text: str
    is_template: bool = False


class EnrollmentSessionCreate(BaseModel):
    prompt_count: int = 5
    include_templates: bool = False
    pack_id: str | None = None


class EnrollmentSessionRead(ORMBaseModel):
    id: UUID
    user_id: UUID
    status: str
    current_pack_id: str | None
    prompt_history: list[str]
    prompts_served_count: int
    accepted_recordings_count: int
    rejected_recordings_count: int
    created_at: datetime
    updated_at: datetime


class EnrollmentSessionBatchRead(ORMBaseModel):
    session: EnrollmentSessionRead
    prompts: list[EnrollmentPromptRead]


class EnrollmentProgressRead(ORMBaseModel):
    accepted_recordings: int
    rejected_recordings: int
    pending_recordings: int
    total_sessions: int
    active_sessions: int
    completed_sessions: int
    voice_streak_days: int
    unique_prompt_count: int
    latest_snapshot_version: str | None = None
