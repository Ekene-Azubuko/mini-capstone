"""Inference routes."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db_session
from app.schemas.inference import BatchTranscriptionResponse
from app.services.inference_service import InferenceService
from app.storage.local import LocalStorageBackend

router = APIRouter(prefix="/inference", tags=["inference"])


@router.post("/{user_id}/recordings/{recording_id}", response_model=BatchTranscriptionResponse)
def transcribe_recording(user_id: UUID, recording_id: UUID, db: Session = Depends(get_db_session)) -> BatchTranscriptionResponse:
    service = InferenceService(db)
    try:
        result = service.transcribe_recording(user_id=user_id, recording_id=recording_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return BatchTranscriptionResponse(**result)


@router.post("/{user_id}/batch", response_model=BatchTranscriptionResponse)
async def transcribe_uploaded_audio(
    user_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
) -> BatchTranscriptionResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    storage = LocalStorageBackend()
    content = await file.read()
    uri = storage.save_bytes(f"temp_inference/{user_id}/{file.filename}", content)
    service = InferenceService(db)
    result = service.transcribe_uploaded_file(user_id, Path(uri))
    return BatchTranscriptionResponse(**result)
