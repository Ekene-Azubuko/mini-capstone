"""Redis-backed queue management for training jobs."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.redis import get_redis_client
from app.models.enums import JobStatus
from app.repositories.training_job_repository import TrainingJobRepository
from app.services.training_job_service import TrainingJobService


class TrainingQueueService:
    """Queue and dequeue training jobs using Redis lists."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.redis = get_redis_client()
        self.jobs = TrainingJobRepository(db)
        self.training_jobs = TrainingJobService(db)

    @property
    def queue_name(self) -> str:
        return self.settings.training_queue_name

    def enqueue_job(self, job_id: UUID):
        """Push a training job ID onto the Redis queue."""
        job = self.jobs.get(job_id)
        if job is None:
            raise ValueError("Training job not found")
        if job.status == JobStatus.RUNNING.value:
            raise ValueError("Training job already running")
        if job.status == JobStatus.SUCCEEDED.value:
            raise ValueError("Training job already completed")
        if job.status == JobStatus.DEAD_LETTER.value:
            raise ValueError("Training job is in the dead-letter state")
        if job.status == JobStatus.QUEUED.value:
            return job

        job.status = JobStatus.QUEUED.value
        payload = dict(job.result_payload or {})
        payload["queue_name"] = self.queue_name
        payload["queued_at"] = datetime.now(UTC).isoformat()
        payload["retry_available"] = False
        job.result_payload = payload
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)

        try:
            self.redis.rpush(self.queue_name, str(job.id))
        except Exception as exc:
            job.status = JobStatus.FAILED.value
            payload = dict(job.result_payload or {})
            payload["enqueue_error"] = str(exc)
            job.result_payload = payload
            self.db.add(job)
            self.db.commit()
            raise RuntimeError(f"Unable to enqueue training job: {exc}") from exc
        return job

    def dequeue_job_id(self, block_seconds: int | None = None) -> UUID | None:
        """Pop the next queued job ID from Redis."""
        timeout = (
            self.settings.training_queue_block_seconds
            if block_seconds is None
            else max(0, block_seconds)
        )
        result = self.redis.blpop(self.queue_name, timeout=timeout)
        if result is None:
            return None
        _, raw_job_id = result
        return UUID(str(raw_job_id))

    def run_next_queued_job(self, block_seconds: int | None = None):
        """Block briefly for the next queued job, then execute it."""
        job_id = self.dequeue_job_id(block_seconds=block_seconds)
        if job_id is None:
            return None
        return self.training_jobs.run_job(job_id)

    def get_queue_stats(self) -> dict[str, int | str]:
        """Return lightweight queue stats for operations and debugging."""
        return {
            "queue_name": self.queue_name,
            "depth": int(self.redis.llen(self.queue_name)),
        }
