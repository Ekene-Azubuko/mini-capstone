"""Voice profile ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import GUID
from app.models.enums import AdapterRefreshState, EnrollmentStatus


class VoiceProfile(Base):
    __tablename__ = "voice_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        GUID(), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("users.id"), unique=True
    )
    base_model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    active_adapter_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    previous_active_adapter_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    candidate_adapter_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    published_adapter_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    training_status: Mapped[str] = mapped_column(
        String(32), default=AdapterRefreshState.COLLECTING_DATA.value, nullable=False
    )
    accepted_recordings_since_last_adapter_refresh: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    accepted_audio_seconds_since_last_adapter_refresh: Mapped[float] = mapped_column(
        Float, default=0.0, nullable=False
    )
    last_adapter_refresh_queued_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_adapter_refresh_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    enrollment_status: Mapped[str] = mapped_column(
        String(32), default=EnrollmentStatus.PENDING.value, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user = relationship("User", back_populates="voice_profile")
