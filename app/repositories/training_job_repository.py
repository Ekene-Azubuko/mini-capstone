"""Repository for training jobs."""

from uuid import UUID

from sqlalchemy import asc, desc, select

from app.models.enums import JobStatus, JobType
from app.models.training_job import TrainingJob
from app.repositories.base import BaseRepository


class TrainingJobRepository(BaseRepository):
    def create(self, **kwargs) -> TrainingJob:
        job = TrainingJob(**kwargs)
        self.db.add(job)
        self.db.flush()
        return job

    def get(self, job_id: UUID) -> TrainingJob | None:
        return self.db.get(TrainingJob, job_id)

    def list_pending_adapter_jobs(self) -> list[TrainingJob]:
        stmt = (
            select(TrainingJob)
            .where(
                TrainingJob.job_type == JobType.ADAPTER_TRAINING.value,
                TrainingJob.status == JobStatus.PENDING.value,
            )
            .order_by(asc(TrainingJob.requested_at))
        )
        return list(self.db.scalars(stmt).all())

    def get_open_adapter_job_for_user(self, user_id: UUID) -> TrainingJob | None:
        stmt = (
            select(TrainingJob)
            .where(
                TrainingJob.user_id == user_id,
                TrainingJob.job_type == JobType.ADAPTER_TRAINING.value,
                TrainingJob.status.in_(
                    [
                        JobStatus.PENDING.value,
                        JobStatus.QUEUED.value,
                        JobStatus.RUNNING.value,
                        JobStatus.RETRYING.value,
                    ]
                ),
            )
            .order_by(desc(TrainingJob.requested_at))
        )
        return self.db.scalar(stmt)
