"""Adapter training routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.adapter import TrainingJobRead
from app.services.adapter_refresh_service import AdapterRefreshService
from app.services.adapter_service import AdapterService
from app.services.training_job_service import TrainingJobService
from app.services.training_queue_service import TrainingQueueService

router = APIRouter(prefix="/adapters", tags=["adapters"])


@router.get("/{user_id}/status")
def get_adapter_refresh_status(  # noqa: B008
    user_id: UUID,
    db: Session = Depends(get_db_session),  # noqa: B008
) -> dict:
    service = AdapterRefreshService(db)
    try:
        return service.get_refresh_status(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{user_id}/train")
def train_adapter(user_id: UUID, db: Session = Depends(get_db_session)) -> dict:  # noqa: B008
    service = AdapterService(db)
    try:
        result = service.train_user_adapter(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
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


@router.post("/{user_id}/jobs", response_model=TrainingJobRead)
def create_training_job(
    user_id: UUID,
    enqueue: bool = Query(default=False),
    db: Session = Depends(get_db_session),  # noqa: B008
) -> TrainingJobRead:  # noqa: B008
    service = TrainingJobService(db)
    job = service.create_adapter_training_job(user_id)
    if enqueue:
        queue = TrainingQueueService(db)
        try:
            job = queue.enqueue_job(job.id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TrainingJobRead.model_validate(job)


@router.post("/jobs/{job_id}/enqueue", response_model=TrainingJobRead)
def enqueue_training_job(  # noqa: B008
    job_id: UUID,
    db: Session = Depends(get_db_session),  # noqa: B008
) -> TrainingJobRead:
    service = TrainingQueueService(db)
    try:
        job = service.enqueue_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TrainingJobRead.model_validate(job)


@router.post("/jobs/{job_id}/run", response_model=TrainingJobRead)
def run_training_job(  # noqa: B008
    job_id: UUID,
    db: Session = Depends(get_db_session),  # noqa: B008
) -> TrainingJobRead:
    service = TrainingJobService(db)
    try:
        job = service.run_job(job_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return TrainingJobRead.model_validate(job)


@router.get("/jobs/{job_id}", response_model=TrainingJobRead)
def get_training_job(  # noqa: B008
    job_id: UUID,
    db: Session = Depends(get_db_session),  # noqa: B008
) -> TrainingJobRead:
    service = TrainingJobService(db)
    job = service.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Training job not found")
    return TrainingJobRead.model_validate(job)


@router.get("/queue/stats")
def get_training_queue_stats(  # noqa: B008
    db: Session = Depends(get_db_session),  # noqa: B008
) -> dict[str, int | str]:
    service = TrainingQueueService(db)
    return service.get_queue_stats()
