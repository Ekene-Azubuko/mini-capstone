"""Repository for recordings."""

from uuid import UUID

from sqlalchemy import func, select

from app.models.enums import RecordingReviewStatus
from app.models.recording import Recording
from app.repositories.base import BaseRepository


class RecordingRepository(BaseRepository):
    def create(self, **kwargs) -> Recording:
        recording = Recording(**kwargs)
        self.db.add(recording)
        self.db.flush()
        return recording

    def get(self, recording_id: UUID) -> Recording | None:
        return self.db.get(Recording, recording_id)

    def list_for_user(self, user_id: UUID) -> list[Recording]:
        stmt = (
            select(Recording)
            .where(Recording.user_id == user_id)
            .order_by(Recording.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_accepted_for_user(self, user_id: UUID) -> list[Recording]:
        stmt = (
            select(Recording)
            .where(Recording.user_id == user_id, Recording.accepted_for_training.is_(True))
            .order_by(Recording.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_for_session(self, session_id: UUID) -> list[Recording]:
        stmt = (
            select(Recording)
            .where(Recording.session_id == session_id)
            .order_by(Recording.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def count_by_review_status(self, user_id: UUID, review_status: str) -> int:
        stmt = select(func.count(Recording.id)).where(
            Recording.user_id == user_id,
            Recording.review_status == review_status,
        )
        return int(self.db.scalar(stmt) or 0)

    def count_accepted_for_user(self, user_id: UUID) -> int:
        return self.count_by_review_status(user_id, RecordingReviewStatus.ACCEPTED.value)

    def accepted_training_summary(self, user_id: UUID) -> dict[str, float | int]:
        stmt = select(
            func.count(Recording.id),
            func.coalesce(func.sum(Recording.duration_seconds), 0.0),
        ).where(
            Recording.user_id == user_id,
            Recording.accepted_for_training.is_(True),
        )
        count, seconds = self.db.execute(stmt).one()
        return {
            "accepted_recordings": int(count or 0),
            "accepted_audio_seconds": float(seconds or 0.0),
        }
