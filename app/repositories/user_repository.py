"""Repository for user persistence."""

from uuid import UUID

from sqlalchemy import select

from app.models.user import User
from app.models.voice_profile import VoiceProfile
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    """User persistence layer."""

    def create(
        self,
        *,
        email: str,
        language_code: str,
        consent_personalization: bool,
        consent_research: bool,
        password_hash: str | None = None,
    ) -> User:
        user = User(
            email=email,
            language_code=language_code,
            consent_personalization=consent_personalization,
            consent_research=consent_research,
            password_hash=password_hash,
        )
        self.db.add(user)
        self.db.flush()
        return user

    def get(self, user_id: UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        return self.db.scalar(stmt)

    def get_voice_profile(self, user_id: UUID) -> VoiceProfile | None:
        stmt = select(VoiceProfile).where(VoiceProfile.user_id == user_id)
        return self.db.scalar(stmt)
