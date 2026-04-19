"""Adapter-aware inference orchestration."""

import time
import uuid
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.adapter_repository import AdapterRepository
from app.repositories.inference_repository import InferenceRepository
from app.repositories.recording_repository import RecordingRepository
from app.services.adapter_service import AdapterService
from app.services.asr_service import BaseASRService


class InferenceService:
    """Runs base or personalized transcription and logs metadata."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.base_asr = BaseASRService()
        self.adapters = AdapterRepository(db)
        self.inference_logs = InferenceRepository(db)
        self.recordings = RecordingRepository(db)
        self.adapter_service = AdapterService(db)

    def _transcribe_with_acoustic_personalization(
        self,
        audio_path: str,
        metadata: dict | None,
    ) -> tuple[str, bool]:
        adapter_weights_uri = self.adapter_service.resolve_adapter_weights_uri(metadata)
        adapter_name = self.adapter_service.resolve_adapter_name(metadata)
        if adapter_weights_uri and adapter_name:
            transcript = self.base_asr.transcribe_one_with_adapter(
                audio_path,
                adapter_weights_uri,
                adapter_name,
            )
            return transcript, True

        return self.base_asr.transcribe_one(audio_path), False

    def transcribe_recording(self, user_id: UUID, recording_id: UUID) -> dict:
        """Transcribe one stored recording using the base model and optional adapter metadata."""
        recording = self.recordings.get(recording_id)
        if recording is None:
            raise ValueError("Recording not found")

        active_adapter = self.adapters.get_active_for_user(user_id)
        start = time.perf_counter()
        fallback_used = False
        adapter_version = None
        personalization_applied = False
        acoustic_personalization_used = False

        try:
            metadata = None
            if active_adapter is not None:
                metadata = self.adapter_service.load_user_adapter_metadata(user_id)
                if metadata is None:
                    fallback_used = True
                else:
                    adapter_version = active_adapter.adapter_version
            transcript, acoustic_personalization_used = (
                self._transcribe_with_acoustic_personalization(recording.audio_uri, metadata)
            )
            if active_adapter is not None and not acoustic_personalization_used:
                adapter_version = None
                fallback_used = True
            personalization_applied = acoustic_personalization_used
        except Exception:
            fallback_used = True
            adapter_version = None
            transcript = self.base_asr.transcribe_one(recording.audio_uri)

        latency_ms = int((time.perf_counter() - start) * 1000)
        log = self.inference_logs.create(
            user_id=user_id,
            request_id=uuid.uuid4(),
            recording_id=recording_id,
            base_model_version=self.base_asr.load_base_model().__class__.__name__,
            adapter_version=adapter_version,
            latency_ms=latency_ms,
            audio_duration_seconds=recording.duration_seconds,
            transcript=transcript,
            confidence=None,
            fallback_used=fallback_used,
        )
        self.db.commit()
        self.db.refresh(log)

        return {
            "transcript": transcript,
            "base_model_version": self.base_asr.load_base_model().__class__.__name__,
            "adapter_version": adapter_version,
            "personalization_applied": personalization_applied,
            "acoustic_personalization_used": acoustic_personalization_used,
            "fallback_used": fallback_used,
            "latency_ms": latency_ms,
            "confidence": None,
            "inference_log_id": log.id,
        }

    def transcribe_uploaded_file(self, user_id: UUID, file_path: Path) -> dict:
        """Temporary batch endpoint support for direct audio file inference."""
        start = time.perf_counter()
        active_adapter = self.adapters.get_active_for_user(user_id)
        metadata = None
        adapter_version = None
        if active_adapter is not None:
            metadata = self.adapter_service.load_user_adapter_metadata(user_id)
            adapter_version = active_adapter.adapter_version if metadata is not None else None
        acoustic_personalization_used = False
        fallback_used = False
        try:
            transcript, acoustic_personalization_used = (
                self._transcribe_with_acoustic_personalization(str(file_path), metadata)
            )
            if active_adapter is not None and not acoustic_personalization_used:
                adapter_version = None
                fallback_used = True
        except Exception:
            fallback_used = True
            adapter_version = None
            transcript = self.base_asr.transcribe_one(str(file_path))
        personalization_applied = acoustic_personalization_used
        latency_ms = int((time.perf_counter() - start) * 1000)
        log = self.inference_logs.create(
            user_id=user_id,
            request_id=uuid.uuid4(),
            recording_id=None,
            base_model_version=self.base_asr.load_base_model().__class__.__name__,
            adapter_version=adapter_version,
            latency_ms=latency_ms,
            audio_duration_seconds=0.0,
            transcript=transcript,
            confidence=None,
            fallback_used=fallback_used,
        )
        self.db.commit()
        self.db.refresh(log)
        return {
            "transcript": transcript,
            "base_model_version": self.base_asr.load_base_model().__class__.__name__,
            "adapter_version": adapter_version,
            "personalization_applied": personalization_applied,
            "acoustic_personalization_used": acoustic_personalization_used,
            "fallback_used": fallback_used,
            "latency_ms": latency_ms,
            "confidence": None,
            "inference_log_id": log.id,
        }
