"""Adapter ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import GUID
from app.models.enums import AdapterKind, AdapterStatus


class Adapter(Base):
    __tablename__ = "adapters"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("users.id"), index=True)
    base_model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    adapter_version: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    adapter_uri: Mapped[str | None] = mapped_column(Text, nullable=True)
    adapter_type: Mapped[str] = mapped_column(
        String(64),
        default=AdapterKind.NEMO_LINEAR_ADAPTER.value,
    )
    train_minutes: Mapped[float] = mapped_column(Float, default=0.0)
    val_wer: Mapped[float | None] = mapped_column(Float, nullable=True)
    test_wer: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=AdapterStatus.TRAINING.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="adapters")
