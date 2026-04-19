"""Automatic adapter refresh trigger logic."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import AdapterRefreshState, JobStatus
from app.repositories.recording_repository import RecordingRepository
from app.repositories.training_job_repository import TrainingJobRepository
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.services.training_job_service import TrainingJobService
from app.services.training_queue_service import TrainingQueueService


@dataclass(slots=True)
class AdapterRefreshTriggerResult:
    """Result of checking whether a new accepted clip should enqueue training."""

    status: str
    enqueued: bool
    job_id: str | None
    reason: str
    accepted_since_last_refresh: int
    accepted_seconds_since_last_refresh: float
    total_accepted_recordings: int
    total_accepted_audio_seconds: float


class AdapterRefreshService:
    """Track accepted clips and enqueue adapter refresh jobs only at thresholds."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.voice_profiles = VoiceProfileRepository(db)
        self.recordings = RecordingRepository(db)
        self.jobs = TrainingJobRepository(db)
        self.training_jobs = TrainingJobService(db)
        self.queue = TrainingQueueService(db)

    def record_accepted_clip_and_maybe_enqueue(
        self,
        *,
        user_id: UUID,
        duration_seconds: float,
    ) -> AdapterRefreshTriggerResult:
        """Increment refresh counters and enqueue training if the user crossed thresholds."""
        profile = self.voice_profiles.get_by_user_id(user_id)
        if profile is None:
            return AdapterRefreshTriggerResult(
                status=AdapterRefreshState.BLOCKED.value,
                enqueued=False,
                job_id=None,
                reason="voice_profile_missing",
                accepted_since_last_refresh=0,
                accepted_seconds_since_last_refresh=0.0,
                total_accepted_recordings=0,
                total_accepted_audio_seconds=0.0,
            )

        self.voice_profiles.increment_accepted_since_refresh(
            profile,
            duration_seconds=duration_seconds,
        )
        summary = self.recordings.accepted_training_summary(user_id)
        open_job = self.jobs.get_open_adapter_job_for_user(user_id)
        if open_job is not None:
            status = self._status_from_job_status(open_job.status)
            profile.training_status = status
            self.db.add(profile)
            self.db.commit()
            return self._result(
                profile=profile,
                summary=summary,
                status=status,
                enqueued=False,
                job_id=str(open_job.id),
                reason=f"training_job_already_{open_job.status}",
            )

        readiness_reason = self._readiness_blocker(profile, summary)
        if readiness_reason is not None:
            profile.training_status = AdapterRefreshState.COLLECTING_DATA.value
            self.db.add(profile)
            self.db.commit()
            return self._result(
                profile=profile,
                summary=summary,
                status=profile.training_status,
                enqueued=False,
                job_id=None,
                reason=readiness_reason,
            )

        if not self.settings.auto_enqueue_adapter_training:
            self.voice_profiles.mark_refresh_blocked(profile)
            self.db.commit()
            return self._result(
                profile=profile,
                summary=summary,
                status=profile.training_status,
                enqueued=False,
                job_id=None,
                reason="auto_enqueue_disabled",
            )

        job = self.training_jobs.create_adapter_training_job(
            user_id,
            trigger="accepted_clip_threshold",
            result_payload={
                "accepted_since_last_adapter_refresh": (
                    profile.accepted_recordings_since_last_adapter_refresh
                ),
                "accepted_audio_seconds_since_last_adapter_refresh": (
                    profile.accepted_audio_seconds_since_last_adapter_refresh
                ),
                **summary,
            },
        )
        try:
            queued = self.queue.enqueue_job(job.id)
        except Exception as exc:
            self.voice_profiles.mark_refresh_blocked(profile)
            self.db.commit()
            return self._result(
                profile=profile,
                summary=summary,
                status=profile.training_status,
                enqueued=False,
                job_id=str(job.id),
                reason=f"enqueue_failed: {exc}",
            )

        self.voice_profiles.mark_refresh_queued(profile)
        self.db.commit()
        return self._result(
            profile=profile,
            summary=summary,
            status=profile.training_status,
            enqueued=True,
            job_id=str(queued.id),
            reason="threshold_reached",
        )

    def get_refresh_status(self, user_id: UUID) -> dict:
        """Return frontend-facing adapter refresh status for one user."""
        profile = self.voice_profiles.get_by_user_id(user_id)
        if profile is None:
            raise ValueError("Voice profile not found")
        summary = self.recordings.accepted_training_summary(user_id)
        open_job = self.jobs.get_open_adapter_job_for_user(user_id)
        status = (
            self._status_from_job_status(open_job.status)
            if open_job is not None
            else profile.training_status
        )
        return {
            "status": status,
            "job_id": str(open_job.id) if open_job is not None else None,
            "open_job_status": open_job.status if open_job is not None else None,
            "active_adapter_version": profile.active_adapter_version,
            "previous_active_adapter_version": profile.previous_active_adapter_version,
            "candidate_adapter_version": profile.candidate_adapter_version,
            "published_adapter_version": profile.published_adapter_version,
            "accepted_since_last_adapter_refresh": (
                profile.accepted_recordings_since_last_adapter_refresh
            ),
            "accepted_audio_seconds_since_last_adapter_refresh": (
                profile.accepted_audio_seconds_since_last_adapter_refresh
            ),
            "total_accepted_recordings": int(summary["accepted_recordings"]),
            "total_accepted_audio_seconds": float(summary["accepted_audio_seconds"]),
            "thresholds": {
                "min_total_accepted_recordings": (
                    self.settings.min_accepted_recordings_for_acoustic_training
                ),
                "min_total_accepted_audio_seconds": (
                    self.settings.min_accepted_audio_seconds_for_acoustic_training
                ),
                "min_new_accepted_recordings": (
                    self.settings.min_new_accepted_recordings_for_adapter_refresh
                ),
                "min_new_accepted_audio_seconds": (
                    self.settings.min_new_accepted_audio_seconds_for_adapter_refresh
                ),
            },
            "auto_enqueue_adapter_training": self.settings.auto_enqueue_adapter_training,
        }

    def _readiness_blocker(self, profile, summary: dict[str, float | int]) -> str | None:
        if (
            int(summary["accepted_recordings"])
            < self.settings.min_accepted_recordings_for_acoustic_training
        ):
            return "waiting_for_total_accepted_recordings"
        if (
            float(summary["accepted_audio_seconds"])
            < self.settings.min_accepted_audio_seconds_for_acoustic_training
        ):
            return "waiting_for_total_accepted_audio_seconds"
        if (
            profile.accepted_recordings_since_last_adapter_refresh
            < self.settings.min_new_accepted_recordings_for_adapter_refresh
        ):
            return "waiting_for_new_accepted_recordings"
        if (
            profile.accepted_audio_seconds_since_last_adapter_refresh
            < self.settings.min_new_accepted_audio_seconds_for_adapter_refresh
        ):
            return "waiting_for_new_accepted_audio_seconds"
        return None

    @staticmethod
    def _status_from_job_status(job_status: str) -> str:
        if job_status in {
            JobStatus.PENDING.value,
            JobStatus.QUEUED.value,
            JobStatus.RETRYING.value,
        }:
            return AdapterRefreshState.QUEUED.value
        if job_status == JobStatus.RUNNING.value:
            return AdapterRefreshState.TRAINING.value
        if job_status == JobStatus.DEAD_LETTER.value:
            return AdapterRefreshState.FAILED.value
        return AdapterRefreshState.COLLECTING_DATA.value

    @staticmethod
    def _result(
        *,
        profile,
        summary: dict[str, float | int],
        status: str,
        enqueued: bool,
        job_id: str | None,
        reason: str,
    ) -> AdapterRefreshTriggerResult:
        return AdapterRefreshTriggerResult(
            status=status,
            enqueued=enqueued,
            job_id=job_id,
            reason=reason,
            accepted_since_last_refresh=(
                profile.accepted_recordings_since_last_adapter_refresh
            ),
            accepted_seconds_since_last_refresh=(
                profile.accepted_audio_seconds_since_last_adapter_refresh
            ),
            total_accepted_recordings=int(summary["accepted_recordings"]),
            total_accepted_audio_seconds=float(summary["accepted_audio_seconds"]),
        )
