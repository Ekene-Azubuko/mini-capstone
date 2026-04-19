"""Repository for voice profiles."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select

from app.models.enums import AdapterRefreshState
from app.models.voice_profile import VoiceProfile
from app.repositories.base import BaseRepository


class VoiceProfileRepository(BaseRepository):
    def create(
        self,
        *,
        user_id: UUID,
        base_model_version: str,
        enrollment_status: str,
    ) -> VoiceProfile:
        profile = VoiceProfile(
            user_id=user_id,
            base_model_version=base_model_version,
            enrollment_status=enrollment_status,
        )
        self.db.add(profile)
        self.db.flush()
        return profile

    def get_by_user_id(self, user_id: UUID) -> VoiceProfile | None:
        stmt = select(VoiceProfile).where(VoiceProfile.user_id == user_id)
        return self.db.scalar(stmt)

    def update_active_adapter(
        self,
        profile: VoiceProfile,
        adapter_version: str | None,
    ) -> VoiceProfile:
        profile.active_adapter_version = adapter_version
        profile.published_adapter_version = adapter_version
        self.db.add(profile)
        self.db.flush()
        return profile

    def increment_accepted_since_refresh(
        self,
        profile: VoiceProfile,
        *,
        duration_seconds: float,
    ) -> VoiceProfile:
        profile.accepted_recordings_since_last_adapter_refresh += 1
        profile.accepted_audio_seconds_since_last_adapter_refresh += float(
            duration_seconds or 0.0
        )
        profile.training_status = AdapterRefreshState.COLLECTING_DATA.value
        self.db.add(profile)
        self.db.flush()
        return profile

    def mark_refresh_queued(self, profile: VoiceProfile) -> VoiceProfile:
        profile.training_status = AdapterRefreshState.QUEUED.value
        profile.last_adapter_refresh_queued_at = datetime.now(UTC)
        self.db.add(profile)
        self.db.flush()
        return profile

    def mark_refresh_training(self, profile: VoiceProfile, adapter_version: str) -> VoiceProfile:
        profile.previous_active_adapter_version = profile.active_adapter_version
        profile.candidate_adapter_version = adapter_version
        profile.training_status = AdapterRefreshState.TRAINING.value
        self.db.add(profile)
        self.db.flush()
        return profile

    def mark_refresh_completed(
        self,
        profile: VoiceProfile,
        *,
        adapter_version: str,
        published: bool,
        consumed_recordings: int | None = None,
        consumed_audio_seconds: float | None = None,
    ) -> VoiceProfile:
        profile.candidate_adapter_version = adapter_version
        if published:
            profile.published_adapter_version = adapter_version
            profile.training_status = AdapterRefreshState.PUBLISHED.value
        else:
            profile.training_status = AdapterRefreshState.COLLECTING_DATA.value
        if consumed_recordings is None:
            profile.accepted_recordings_since_last_adapter_refresh = 0
        else:
            profile.accepted_recordings_since_last_adapter_refresh = max(
                0,
                profile.accepted_recordings_since_last_adapter_refresh - consumed_recordings,
            )
        if consumed_audio_seconds is None:
            profile.accepted_audio_seconds_since_last_adapter_refresh = 0.0
        else:
            profile.accepted_audio_seconds_since_last_adapter_refresh = max(
                0.0,
                profile.accepted_audio_seconds_since_last_adapter_refresh
                - consumed_audio_seconds,
            )
        profile.last_adapter_refresh_completed_at = datetime.now(UTC)
        self.db.add(profile)
        self.db.flush()
        return profile

    def mark_refresh_failed(self, profile: VoiceProfile) -> VoiceProfile:
        profile.training_status = AdapterRefreshState.FAILED.value
        self.db.add(profile)
        self.db.flush()
        return profile

    def mark_refresh_blocked(self, profile: VoiceProfile) -> VoiceProfile:
        profile.training_status = AdapterRefreshState.BLOCKED.value
        self.db.add(profile)
        self.db.flush()
        return profile
