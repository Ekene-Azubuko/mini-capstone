"""Dataset snapshot ORM model."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import GUID


class DatasetSnapshot(Base):
    __tablename__ = "dataset_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(GUID(), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("users.id"), index=True)
    snapshot_version: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    train_manifest_uri: Mapped[str] = mapped_column(Text, nullable=False)
    val_manifest_uri: Mapped[str] = mapped_column(Text, nullable=False)
    test_manifest_uri: Mapped[str] = mapped_column(Text, nullable=False)
    accepted_recording_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    coverage_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
