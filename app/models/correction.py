"""Correction ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import GUID


class Correction(Base):
    __tablename__ = "corrections"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    inference_log_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("inference_logs.id"), index=True
    )
    original_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    corrected_audio_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    inference_log = relationship("InferenceLog", back_populates="corrections")
