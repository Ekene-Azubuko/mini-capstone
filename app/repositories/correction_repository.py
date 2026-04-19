"""Repository for corrections."""

from uuid import UUID

from sqlalchemy import func, select

from app.models.correction import Correction
from app.models.inference_log import InferenceLog
from app.repositories.base import BaseRepository


class CorrectionRepository(BaseRepository):
    def create(self, **kwargs) -> Correction:
        correction = Correction(**kwargs)
        self.db.add(correction)
        self.db.flush()
        return correction

    def count_for_user(self, user_id: UUID) -> int:
        stmt = (
            select(func.count(Correction.id))
            .join(InferenceLog, InferenceLog.id == Correction.inference_log_id)
            .where(InferenceLog.user_id == user_id)
        )
        return int(self.db.scalar(stmt) or 0)

    def total_corrected_audio_seconds_for_user(self, user_id: UUID) -> float:
        stmt = (
            select(func.coalesce(func.sum(Correction.corrected_audio_seconds), 0.0))
            .join(InferenceLog, InferenceLog.id == Correction.inference_log_id)
            .where(InferenceLog.user_id == user_id)
        )
        return float(self.db.scalar(stmt) or 0.0)

    def list_for_user(self, user_id: UUID) -> list[Correction]:
        stmt = (
            select(Correction)
            .join(InferenceLog, InferenceLog.id == Correction.inference_log_id)
            .where(InferenceLog.user_id == user_id)
        )
        return list(self.db.scalars(stmt).all())
