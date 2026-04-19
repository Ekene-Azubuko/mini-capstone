"""Correction routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.inference import CorrectionCreate
from app.services.correction_service import CorrectionService

router = APIRouter(prefix="/corrections", tags=["corrections"])


@router.post("/{user_id}/{inference_log_id}")
def add_correction(user_id, inference_log_id, payload: CorrectionCreate, db: Session = Depends(get_db_session)) -> dict:
    service = CorrectionService(db)
    try:
        correction = service.add_correction(
            inference_log_id=inference_log_id,
            corrected_transcript=payload.corrected_transcript,
            corrected_audio_seconds=payload.corrected_audio_seconds,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "correction_id": str(correction.id),
        "should_trigger_retraining": service.should_trigger_retraining(user_id),
    }
