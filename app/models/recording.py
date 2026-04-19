"""Recording ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import GUID
from app.models.enums import PromptType, RecordingReviewStatus, SplitType


class Recording(Base):
    __tablename__ = "recordings"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("users.id"), index=True)
    session_id: Mapped[uuid.UUID] = mapped_column(GUID(), index=True)
    prompt_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    audio_uri: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_type: Mapped[str] = mapped_column(String(32), default=PromptType.SCRIPTED.value)
    device_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    environment_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sample_rate: Mapped[int] = mapped_column(nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    human_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    qa_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    prompt_match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(32), default=RecordingReviewStatus.PENDING.value, nullable=False
    )
    accepted_for_training: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    split: Mapped[str] = mapped_column(String(16), default=SplitType.UNASSIGNED.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="recordings")
