"""Repository for enrollment sessions."""

from uuid import UUID

from sqlalchemy import desc, select

from app.models.enrollment_session import EnrollmentSession
from app.models.enums import SessionStatus
from app.repositories.base import BaseRepository


class EnrollmentSessionRepository(BaseRepository):
    def create(self, **kwargs) -> EnrollmentSession:
        session = EnrollmentSession(**kwargs)
        self.db.add(session)
        self.db.flush()
        return session

    def get(self, session_id: UUID) -> EnrollmentSession | None:
        return self.db.get(EnrollmentSession, session_id)

    def get_active_for_user(self, user_id: UUID) -> EnrollmentSession | None:
        stmt = (
            select(EnrollmentSession)
            .where(
                EnrollmentSession.user_id == user_id,
                EnrollmentSession.status == SessionStatus.ACTIVE.value,
            )
            .order_by(desc(EnrollmentSession.created_at))
        )
        return self.db.scalar(stmt)

    def list_for_user(self, user_id: UUID) -> list[EnrollmentSession]:
        stmt = (
            select(EnrollmentSession)
            .where(EnrollmentSession.user_id == user_id)
            .order_by(desc(EnrollmentSession.created_at))
        )
        return list(self.db.scalars(stmt).all())
