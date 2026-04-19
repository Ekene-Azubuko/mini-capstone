"""Repository for inference logs."""

from uuid import UUID

from sqlalchemy import select

from app.models.inference_log import InferenceLog
from app.repositories.base import BaseRepository


class InferenceRepository(BaseRepository):
    def create(self, **kwargs) -> InferenceLog:
        log = InferenceLog(**kwargs)
        self.db.add(log)
        self.db.flush()
        return log

    def get(self, inference_log_id: UUID) -> InferenceLog | None:
        return self.db.get(InferenceLog, inference_log_id)

    def list_for_user(self, user_id: UUID) -> list[InferenceLog]:
        stmt = select(InferenceLog).where(InferenceLog.user_id == user_id)
        return list(self.db.scalars(stmt).all())
