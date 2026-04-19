"""Background job entry points.

This module now supports both direct execution and a simple Redis-backed queue loop.
"""

from collections.abc import Callable
from os import getenv
from time import sleep

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.services.training_job_service import TrainingJobService
from app.services.training_queue_service import TrainingQueueService


def run_adapter_training_job(db: Session, job_id):
    """Run adapter training synchronously inside a worker process."""
    service = TrainingJobService(db)
    return service.run_job(job_id)


def run_next_queued_adapter_training_job(db: Session, block_seconds: int | None = None):
    """Block for the next queued training job and execute it."""
    service = TrainingQueueService(db)
    return service.run_next_queued_job(block_seconds=block_seconds)


def run_training_queue_worker(
    *,
    session_factory: Callable[[], Session] = SessionLocal,
    max_jobs: int | None = None,
    idle_sleep_seconds: float = 0.5,
) -> int:
    """Run a simple worker loop that pulls adapter jobs from Redis."""
    jobs_processed = 0
    while max_jobs is None or jobs_processed < max_jobs:
        db = session_factory()
        try:
            job = run_next_queued_adapter_training_job(db)
            if job is None:
                sleep(idle_sleep_seconds)
                continue
            jobs_processed += 1
        finally:
            db.close()
    return jobs_processed


def _optional_int_from_env(name: str) -> int | None:
    value = getenv(name)
    if value is None or value.strip() == "":
        return None
    return int(value)


def main() -> None:
    """Run the Redis-backed adapter worker as a long-lived process."""
    max_jobs = _optional_int_from_env("TRAINING_WORKER_MAX_JOBS")
    idle_sleep_seconds = float(getenv("TRAINING_WORKER_IDLE_SLEEP_SECONDS", "0.5"))
    displayed_max_jobs = "unlimited" if max_jobs is None else max_jobs
    print(
        "Training queue worker started "
        f"(max_jobs={displayed_max_jobs}, idle_sleep_seconds={idle_sleep_seconds})",
        flush=True,
    )
    try:
        processed = run_training_queue_worker(
            max_jobs=max_jobs,
            idle_sleep_seconds=idle_sleep_seconds,
        )
    except KeyboardInterrupt:
        print("Training queue worker stopped.", flush=True)
        return
    print(f"Training queue worker finished after {processed} job(s).", flush=True)


if __name__ == "__main__":
    main()
