"""Correction storage and retraining triggers."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories.correction_repository import CorrectionRepository
from app.repositories.inference_repository import InferenceRepository


class CorrectionService:
    """Stores user transcript corrections and evaluates retraining readiness."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.corrections = CorrectionRepository(db)
        self.inferences = InferenceRepository(db)

    def add_correction(
        self,
        *,
        inference_log_id: UUID,
        corrected_transcript: str,
        corrected_audio_seconds: float,
    ):
        inference = self.inferences.get(inference_log_id)
        if inference is None:
            raise ValueError("Inference log not found")
        correction = self.corrections.create(
            inference_log_id=inference_log_id,
            original_transcript=inference.transcript,
            corrected_transcript=corrected_transcript,
            corrected_audio_seconds=corrected_audio_seconds,
        )
        self.db.commit()
        self.db.refresh(correction)
        return correction

    def should_trigger_retraining(self, user_id: UUID) -> bool:
        count = self.corrections.count_for_user(user_id)
        seconds = self.corrections.total_corrected_audio_seconds_for_user(user_id)
        return (
            count >= self.settings.min_corrections_for_retrain
            or seconds >= self.settings.min_corrected_audio_seconds_for_retrain
        )
