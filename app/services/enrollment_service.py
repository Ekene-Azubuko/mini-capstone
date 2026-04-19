"""Services for user enrollment and recording ingestion."""

from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import EnrollmentStatus, SplitType
from app.repositories.enrollment_session_repository import EnrollmentSessionRepository
from app.repositories.recording_repository import RecordingRepository
from app.repositories.user_repository import UserRepository
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.services.adapter_refresh_service import AdapterRefreshService
from app.services.enrollment_prompt_service import EnrollmentPromptService
from app.services.enrollment_session_service import EnrollmentSessionService
from app.services.recording_review_service import RecordingReviewService
from app.storage.local import LocalStorageBackend
from app.utils.audio import inspect_audio_quality, normalize_and_resample_audio
from app.utils.text import normalize_transcript


class EnrollmentService:
    """Coordinates user enrollment and audio ingestion."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.users = UserRepository(db)
        self.voice_profiles = VoiceProfileRepository(db)
        self.recordings = RecordingRepository(db)
        self.sessions = EnrollmentSessionRepository(db)
        self.session_flow = EnrollmentSessionService(db)
        self.prompts = EnrollmentPromptService()
        self.reviewer = RecordingReviewService()
        self.adapter_refresh = AdapterRefreshService(db)
        self.storage = LocalStorageBackend()
        self.settings = get_settings()

    def ensure_voice_profile(self, user_id: UUID) -> None:
        """Create a voice profile if one does not already exist."""
        profile = self.voice_profiles.get_by_user_id(user_id)
        if profile is None:
            self.voice_profiles.create(
                user_id=user_id,
                base_model_version=self.settings.base_model_name,
                enrollment_status=EnrollmentStatus.PENDING.value,
            )
            self.db.commit()

    def ingest_recording(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        prompt_id: str | None,
        file_bytes: bytes,
        filename: str,
        prompt_text: str | None,
        prompt_type: str,
        device_type: str | None,
        environment_type: str | None,
        human_transcript: str | None,
    ):
        """Persist raw audio, normalize it, compute quality, and create recording metadata."""
        self.ensure_voice_profile(user_id)
        resolved_prompt_text = (
            self.prompts.resolve_prompt_text(prompt_id, prompt_text) if prompt_id else prompt_text
        )
        raw_uri = self.storage.save_bytes(
            f"raw_audio/{user_id}/{session_id}/{filename}",
            file_bytes,
        )
        normalized_path = (
            self.settings.storage_root
            / f"normalized_audio/{user_id}/{session_id}/{Path(filename).stem}.wav"
        )
        normalize_and_resample_audio(
            Path(raw_uri),
            normalized_path,
            self.settings.default_sample_rate,
        )
        quality = inspect_audio_quality(normalized_path)
        review = self.reviewer.review(
            audio_path=normalized_path,
            quality=quality,
            expected_text=resolved_prompt_text,
        )
        transcript = human_transcript or resolved_prompt_text or ""
        normalized_transcript = normalize_transcript(transcript) if transcript else None
        split = SplitType.UNASSIGNED.value
        recording = self.recordings.create(
            user_id=user_id,
            session_id=session_id,
            prompt_id=prompt_id,
            audio_uri=str(normalized_path),
            prompt_text=resolved_prompt_text,
            prompt_type=prompt_type,
            device_type=device_type,
            environment_type=environment_type,
            sample_rate=quality.sample_rate,
            duration_seconds=quality.duration_seconds,
            human_transcript=human_transcript,
            normalized_transcript=normalized_transcript,
            qa_transcript=review.qa_transcript,
            quality_score=quality.quality_score,
            prompt_match_score=review.prompt_match_score,
            review_status=review.review_status,
            accepted_for_training=review.accepted_for_training,
            rejection_reason=review.rejection_reason,
            split=split,
        )
        session = self.sessions.get(session_id)
        if session is not None:
            if review.accepted_for_training:
                session.accepted_recordings_count += 1
            else:
                session.rejected_recordings_count += 1
            if prompt_id is not None:
                self.session_flow.rotate_prompt_to_bottom(
                    user_id=user_id,
                    session_id=session_id,
                    prompt_id=prompt_id,
                )
            self.db.add(session)
        self.db.commit()
        if review.accepted_for_training:
            self.adapter_refresh.record_accepted_clip_and_maybe_enqueue(
                user_id=user_id,
                duration_seconds=quality.duration_seconds,
            )
        self.db.refresh(recording)
        return recording
