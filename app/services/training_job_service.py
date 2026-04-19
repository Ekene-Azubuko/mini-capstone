"""Training job lifecycle management."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import JobStatus, JobType
from app.repositories.training_job_repository import TrainingJobRepository
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.services.adapter_service import AdapterService


class TrainingJobService:
    """Queue-agnostic training job orchestration."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.jobs = TrainingJobRepository(db)
        self.voice_profiles = VoiceProfileRepository(db)
        self.adapters = AdapterService(db)

    def create_adapter_training_job(
        self,
        user_id: UUID,
        *,
        trigger: str = "manual",
        result_payload: dict | None = None,
    ):
        job = self.jobs.create(
            user_id=user_id,
            job_type=JobType.ADAPTER_TRAINING.value,
            status=JobStatus.PENDING.value,
            max_attempts=self.settings.training_job_max_attempts,
            result_payload={
                "trigger": trigger,
                **(result_payload or {}),
            },
        )
        self.db.commit()
        self.db.refresh(job)
        return job

    def get_job(self, job_id: UUID):
        return self.jobs.get(job_id)

    def run_job(self, job_id: UUID):
        job = self.jobs.get(job_id)
        if job is None:
            raise ValueError("Training job not found")
        if job.status == JobStatus.RUNNING.value:
            raise ValueError("Training job already running")
        if job.status == JobStatus.SUCCEEDED.value:
            raise ValueError("Training job already completed")
        if job.status == JobStatus.DEAD_LETTER.value:
            raise ValueError("Training job is in the dead-letter state")

        job.status = JobStatus.RUNNING.value
        job.started_at = datetime.now(UTC)
        job.finished_at = None
        job.error_message = None
        self.db.add(job)
        self.db.commit()

        try:
            result = self.adapters.train_user_adapter(job.user_id, job=job)
            job.status = JobStatus.SUCCEEDED.value
            job.finished_at = datetime.now(UTC)
            job.adapter_version = result.adapter_version
            job.dataset_snapshot_version = result.dataset_snapshot_version
            job.result_payload = {
                "adapter_version": result.adapter_version,
                "adapter_uri": result.adapter_uri,
                "adapter_kind": result.adapter_kind,
                "adapter_config_uri": result.adapter_config_uri,
                "adapter_weights_uri": result.adapter_weights_uri,
                "evaluation_report_uri": result.evaluation_report_uri,
                "acoustic_training_plan_uri": result.acoustic_training_plan_uri,
                "acoustic_training_ready": result.acoustic_training_ready,
                "acoustic_training_status": result.acoustic_training_status,
                "acoustic_training_report_uri": result.acoustic_training_report_uri,
                "train_minutes": result.train_minutes,
                "val_wer": result.val_wer,
                "test_wer": result.test_wer,
                "published": result.published,
                "dataset_snapshot_version": result.dataset_snapshot_version,
            }
        except Exception as exc:
            retry_count = int(job.retry_count or 0) + 1
            job.retry_count = retry_count
            job.status = (
                JobStatus.RETRYING.value
                if retry_count < int(job.max_attempts or self.settings.training_job_max_attempts)
                else JobStatus.DEAD_LETTER.value
            )
            job.finished_at = datetime.now(UTC)
            job.error_message = str(exc)
            payload = dict(job.result_payload or {})
            payload.update(
                {
                    "last_error": str(exc),
                    "retry_count": retry_count,
                    "max_attempts": job.max_attempts,
                    "retry_available": job.status == JobStatus.RETRYING.value,
                }
            )
            job.result_payload = payload
            profile = self.voice_profiles.get_by_user_id(job.user_id)
            if profile is not None:
                self.voice_profiles.mark_refresh_failed(profile)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job
