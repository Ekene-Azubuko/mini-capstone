"""User request and response schemas."""

from uuid import UUID

from pydantic import EmailStr, Field

from app.schemas.common import ORMBaseModel, TimestampedSchema


class UserCreate(ORMBaseModel):
    email: EmailStr
    language_code: str = "en-US"
    consent_personalization: bool = False
    consent_research: bool = False


class SignupCreate(UserCreate):
    password: str = Field(min_length=8)


class LoginCreate(ORMBaseModel):
    email: EmailStr
    password: str


class UserRead(TimestampedSchema):
    email: EmailStr
    language_code: str
    consent_personalization: bool
    consent_research: bool


class VoiceProfileRead(ORMBaseModel):
    id: UUID
    user_id: UUID
    base_model_version: str
    active_adapter_version: str | None
    previous_active_adapter_version: str | None = None
    candidate_adapter_version: str | None = None
    published_adapter_version: str | None = None
    training_status: str
    accepted_recordings_since_last_adapter_refresh: int
    accepted_audio_seconds_since_last_adapter_refresh: float
    enrollment_status: str


class AuthSessionRead(ORMBaseModel):
    user: UserRead
    voice_profile: VoiceProfileRead
