"""Enrollment session ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import GUID
from app.models.enums import SessionStatus


class EnrollmentSession(Base):
    __tablename__ = "enrollment_sessions"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default=SessionStatus.ACTIVE.value, nullable=False)
    current_pack_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt_history: Mapped[list[str]] = mapped_column(JSON, default=list)
    prompts_served_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accepted_recordings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_recordings_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
