"""Inference request and response schemas."""

from uuid import UUID

from pydantic import BaseModel


class BatchTranscriptionResponse(BaseModel):
    transcript: str
    base_model_version: str
    adapter_version: str | None = None
    personalization_applied: bool = False
    acoustic_personalization_used: bool = False
    fallback_used: bool = False
    latency_ms: int
    confidence: float | None = None
    inference_log_id: UUID


class CorrectionCreate(BaseModel):
    corrected_transcript: str
    corrected_audio_seconds: float = 0.0
