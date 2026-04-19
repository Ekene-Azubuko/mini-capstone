"""Acoustic training readiness checks and plan generation."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories.recording_repository import RecordingRepository
from app.services.acoustic_adapter_utils import build_nemo_adapter_name
from app.storage.local import LocalStorageBackend


@dataclass(slots=True)
class AcousticTrainingReadiness:
    """Describe whether a user's accepted data is enough for acoustic adaptation."""

    eligible: bool
    accepted_recordings: int
    accepted_audio_seconds: float
    min_required_recordings: int
    min_required_audio_seconds: float
    missing_requirements: list[str]


@dataclass(slots=True)
class AcousticTrainingPlan:
    """Materialized acoustic training plan stored next to adapter artifacts."""

    plan_uri: str
    expected_adapter_weights_uri: str
    adapter_weights_uri: str | None
    ready_for_execution: bool
    payload: dict


class AcousticTrainingService:
    """Build the acoustic training request for NeMo linear-adapter runtime."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.recordings = RecordingRepository(db)
        self.storage = LocalStorageBackend()

    def assess_readiness(self, recordings: list) -> AcousticTrainingReadiness:
        accepted_recordings = len(recordings)
        accepted_audio_seconds = sum(
            float(recording.duration_seconds or 0.0) for recording in recordings
        )
        missing_requirements: list[str] = []

        if accepted_recordings < self.settings.min_accepted_recordings_for_acoustic_training:
            min_recordings = self.settings.min_accepted_recordings_for_acoustic_training
            missing_requirements.append(
                f"Need at least {min_recordings} accepted recordings"
            )
        min_audio_seconds = self.settings.min_accepted_audio_seconds_for_acoustic_training
        if accepted_audio_seconds < float(min_audio_seconds):
            missing_requirements.append(
                "Need at least "
                f"{min_audio_seconds} seconds of accepted audio"
            )

        return AcousticTrainingReadiness(
            eligible=not missing_requirements,
            accepted_recordings=accepted_recordings,
            accepted_audio_seconds=accepted_audio_seconds,
            min_required_recordings=self.settings.min_accepted_recordings_for_acoustic_training,
            min_required_audio_seconds=float(self.settings.min_accepted_audio_seconds_for_acoustic_training),
            missing_requirements=missing_requirements,
        )

    def build_training_plan(
        self,
        *,
        user_id: UUID,
        adapter_version: str,
        dataset_snapshot_version: str,
        manifests: dict[str, str],
    ) -> AcousticTrainingPlan:
        recordings = self.recordings.list_accepted_for_user(user_id)
        readiness = self.assess_readiness(recordings)
        split_counts = {
            "train": sum(1 for recording in recordings if recording.split == "train"),
            "val": sum(1 for recording in recordings if recording.split == "val"),
            "test": sum(1 for recording in recordings if recording.split == "test"),
        }

        artifact_dir = self.settings.storage_root / "adapters" / str(user_id) / adapter_version
        expected_adapter_weights_uri = str(artifact_dir / self.settings.acoustic_adapter_filename)
        adapter_weights_uri = (
            expected_adapter_weights_uri if Path(expected_adapter_weights_uri).exists() else None
        )
        adapter_name = build_nemo_adapter_name(
            adapter_version,
            module_name=self.settings.acoustic_adapter_module_name,
        )
        payload = {
            "backend": self.settings.acoustic_training_backend,
            "strategy": self.settings.acoustic_training_strategy,
            "execution_state": "ready_for_runtime_training"
            if readiness.eligible
            else "blocked_waiting_for_more_data",
            "base_model_name": self.settings.base_model_name,
            "adapter_version": adapter_version,
            "dataset_snapshot_version": dataset_snapshot_version,
            "manifests": {
                "train": manifests["train"],
                "val": manifests["val"],
                "test": manifests["test"],
            },
            "output": {
                "artifact_dir": str(artifact_dir),
                "adapter_weights_uri": expected_adapter_weights_uri,
            },
            "adapter": {
                "kind": "nemo_linear_adapter",
                "name": adapter_name,
                "module_name": self.settings.acoustic_adapter_module_name,
                "weights_uri": expected_adapter_weights_uri,
            },
            "readiness": asdict(readiness),
            "split_counts": split_counts,
            "hyperparameters": {
                "max_epochs": self.settings.acoustic_max_epochs,
                "batch_size": self.settings.acoustic_batch_size,
                "learning_rate": self.settings.acoustic_learning_rate,
                "freeze_encoder": self.settings.acoustic_freeze_encoder,
                "num_workers": self.settings.acoustic_num_workers,
                "pin_memory": self.settings.acoustic_pin_memory,
                "trim_silence": self.settings.acoustic_trim_silence,
                "adapter_dim": self.settings.acoustic_adapter_dim,
                "adapter_dropout": self.settings.acoustic_adapter_dropout,
            },
            "notes": [
                "This plan is the acoustic personalization contract for the NeMo adapter runtime.",
                "output.adapter_weights_uri is the only success artifact for personalization.",
                "If adapter weights are not produced, the user remains on the base model.",
            ],
        }
        plan_uri = self.storage.save_text(
            f"adapters/{user_id}/{adapter_version}/acoustic_training_plan.json",
            json.dumps(payload, indent=2),
        )
        return AcousticTrainingPlan(
            plan_uri=plan_uri,
            expected_adapter_weights_uri=expected_adapter_weights_uri,
            adapter_weights_uri=adapter_weights_uri,
            ready_for_execution=readiness.eligible,
            payload=payload,
        )
