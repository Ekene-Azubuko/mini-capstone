"""Adapter management and training orchestration."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import AdapterKind, AdapterStatus, SplitType
from app.repositories.adapter_repository import AdapterRepository
from app.repositories.recording_repository import RecordingRepository
from app.repositories.user_repository import UserRepository
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.services.acoustic_adapter_training_service import (
    AcousticAdapterTrainingError,
    AcousticAdapterTrainingService,
)
from app.services.acoustic_adapter_utils import build_nemo_adapter_name
from app.services.acoustic_training_service import AcousticTrainingService
from app.services.asr_service import BaseASRService
from app.services.evaluation_service import EvaluationService
from app.services.preprocessing_service import PreprocessingService
from app.storage.local import LocalStorageBackend


@dataclass(slots=True)
class AdapterTrainingResult:
    adapter_version: str
    adapter_uri: str
    adapter_kind: str
    adapter_config_uri: str
    adapter_weights_uri: str | None
    evaluation_report_uri: str
    acoustic_training_plan_uri: str | None
    acoustic_training_ready: bool
    acoustic_training_status: str
    acoustic_training_report_uri: str | None
    train_minutes: float
    val_wer: float
    test_wer: float
    published: bool
    dataset_snapshot_version: str


@dataclass(slots=True)
class AdapterArtifactResult:
    metadata_uri: str
    adapter_kind: str
    adapter_config_uri: str
    adapter_weights_uri: str | None
    evaluation_report_uri: str


class AdapterTrainingBackend:
    """Framework-specific training backend.

    The NeMo adapter attachment details are isolated here because the exact API can
    vary between versions. The surrounding orchestration is fully implemented.
    """

    def train(
        self,
        *,
        adapter_version: str,
        base_model_name: str,
        dataset_snapshot_version: str,
        acoustic_plan_payload: dict | None,
        acoustic_training_plan_uri: str | None,
        adapter_weights_uri: str,
        adapter_name: str,
        adapter_trainable_parameter_count: int,
        adapter_artifact_size_bytes: int,
        acoustic_training_status: str,
        acoustic_training_report_uri: str | None,
        train_minutes: float,
        base_val_wer: float,
        personalized_val_wer: float,
        base_test_wer: float,
        personalized_test_wer: float,
        published: bool,
        train_manifest: str,
        val_manifest: str,
        test_manifest: str,
        output_dir: Path,
    ) -> AdapterArtifactResult:
        """Write a NeMo linear adapter artifact for one user refresh."""
        output_dir.mkdir(parents=True, exist_ok=True)

        if not adapter_weights_uri or not adapter_name:
            raise ValueError("NeMo linear adapter weights and adapter name are required")

        adapter_kind = AdapterKind.NEMO_LINEAR_ADAPTER.value
        adapter_weights_size_bytes = adapter_artifact_size_bytes
        if adapter_weights_size_bytes == 0:
            adapter_weights_size_bytes = self._size_bytes(adapter_weights_uri) or 0
        acoustic_plan_adapter = (acoustic_plan_payload or {}).get("adapter", {})
        adapter_module_name = acoustic_plan_adapter.get("module_name", "encoder")
        metadata_path = output_dir / "adapter_metadata.json"
        adapter_config_path = output_dir / "adapter_config.json"
        evaluation_report_path = output_dir / "evaluation_report.json"

        relative_test_improvement = None
        if base_test_wer > 0:
            relative_test_improvement = (base_test_wer - personalized_test_wer) / base_test_wer

        adapter_config = {
            "artifact_contract_version": 3,
            "adapter_kind": adapter_kind,
            "adapter_version": adapter_version,
            "base_model_id": base_model_name,
            "base_model_runtime": "nemo",
            "adapter_weights": {
                "uri": adapter_weights_uri,
                "format": "nemo_adapter_pt" if adapter_weights_uri else None,
                "trainable_parameter_count": adapter_trainable_parameter_count,
                "artifact_size_bytes": adapter_weights_size_bytes,
            },
            "nemo_adapter": {
                "target_kind": AdapterKind.NEMO_LINEAR_ADAPTER.value,
                "module_name": adapter_module_name,
                "name": adapter_name,
                "requires_adapter_compatible_module_replacement": True,
                "status": "trained",
            },
        }
        evaluation_report = {
            "artifact_contract_version": 3,
            "adapter_version": adapter_version,
            "adapter_kind": adapter_kind,
            "dataset_snapshot_version": dataset_snapshot_version,
            "metrics": {
                "val": {
                    "base_wer": base_val_wer,
                    "personalized_wer": personalized_val_wer,
                },
                "test": {
                    "base_wer": base_test_wer,
                    "personalized_wer": personalized_test_wer,
                    "relative_improvement": relative_test_improvement,
                },
            },
            "publish": {
                "published": published,
                "policy": (
                    "publish when test WER improves by at least 5 percent, "
                    "or when base WER is zero"
                ),
            },
            "fallback_behavior": {
                "base_model_fallback_available": True,
                "fallback_path": "base_model",
                "adapter_fallback": True,
            },
        }
        metadata = {
            "artifact_contract_version": 3,
            "adapter_version": adapter_version,
            "adapter_kind": adapter_kind,
            "base_model_id": base_model_name,
            "base_model_name": base_model_name,
            "base_model_runtime": "nemo",
            "dataset_snapshot_version": dataset_snapshot_version,
            "adapter_config_uri": str(adapter_config_path),
            "adapter_weights_uri": adapter_weights_uri,
            "adapter_name": adapter_name,
            "adapter_trainable_parameter_count": adapter_trainable_parameter_count,
            "adapter_artifact_size_bytes": adapter_weights_size_bytes,
            "evaluation_report_uri": str(evaluation_report_path),
            "acoustic_adapter": acoustic_plan_payload or {},
            "acoustic_training_plan_uri": acoustic_training_plan_uri,
            "acoustic_training_status": acoustic_training_status,
            "acoustic_training_report_uri": acoustic_training_report_uri,
            "train_manifest": train_manifest,
            "val_manifest": val_manifest,
            "test_manifest": test_manifest,
            "manifests": {
                "train": train_manifest,
                "val": val_manifest,
                "test": test_manifest,
            },
            "training": {
                "train_minutes": train_minutes,
                "acoustic_training_status": acoustic_training_status,
            },
            "evaluation": evaluation_report["metrics"],
            "publish": evaluation_report["publish"],
            "fallback_behavior": evaluation_report["fallback_behavior"],
            "artifacts": {
                "metadata_uri": str(metadata_path),
                "adapter_config_uri": str(adapter_config_path),
                "adapter_weights_uri": adapter_weights_uri,
                "adapter_name": adapter_name,
                "evaluation_report_uri": str(evaluation_report_path),
                "acoustic_training_plan_uri": acoustic_training_plan_uri,
            },
            "personalization_mode": "nemo_linear_adapter",
            "nemo_training_status": acoustic_training_status,
        }

        self._write_json(adapter_config_path, adapter_config)
        self._write_json(evaluation_report_path, evaluation_report)
        self._write_json(metadata_path, metadata)

        return AdapterArtifactResult(
            metadata_uri=str(metadata_path),
            adapter_kind=adapter_kind,
            adapter_config_uri=str(adapter_config_path),
            adapter_weights_uri=adapter_weights_uri,
            evaluation_report_uri=str(evaluation_report_path),
        )

    @staticmethod
    def _write_json(path: Path, payload: dict) -> None:
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @staticmethod
    def _size_bytes(uri: str | None) -> int | None:
        if not uri:
            return None
        path = Path(uri)
        return path.stat().st_size if path.exists() else None


class AdapterService:
    """Coordinates adapter training, versioning, saving, and publish gating."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.adapters = AdapterRepository(db)
        self.users = UserRepository(db)
        self.voice_profiles = VoiceProfileRepository(db)
        self.recordings = RecordingRepository(db)
        self.preprocessor = PreprocessingService(db)
        self.acoustic_training = AcousticTrainingService(db)
        self.acoustic_adapter_runtime = AcousticAdapterTrainingService()
        self.evaluator = EvaluationService()
        self.storage = LocalStorageBackend()
        self.training_backend = AdapterTrainingBackend()
        self.base_asr = BaseASRService()

    def build_adapter_version(self, user_id: UUID) -> str:
        timestamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
        return f"adapter-{user_id}-{timestamp}"

    def should_publish(self, base_test_wer: float, personalized_test_wer: float) -> bool:
        """Simple publish gate based on relative WER improvement."""
        if base_test_wer <= 0:
            return True
        relative_improvement = (base_test_wer - personalized_test_wer) / base_test_wer
        return relative_improvement >= 0.05

    def _evaluate_recordings(
        self,
        recordings: list,
        adapter_weights_uri: str,
        adapter_name: str,
    ) -> tuple[float, float]:
        if not recordings:
            return 1.0, 1.0

        base_scores: list[float] = []
        personalized_scores: list[float] = []
        for recording in recordings:
            reference = (
                recording.prompt_text
                or recording.human_transcript
                or recording.normalized_transcript
                or ""
            )
            if not reference:
                continue
            base_hypothesis = recording.qa_transcript
            if base_hypothesis is None:
                try:
                    base_hypothesis = self.base_asr.transcribe_one(recording.audio_uri)
                except Exception:  # pragma: no cover
                    base_hypothesis = reference
            personalized_base_hypothesis = base_hypothesis
            if adapter_weights_uri and adapter_name:
                try:
                    personalized_base_hypothesis = self.base_asr.transcribe_one_with_adapter(
                        recording.audio_uri,
                        adapter_weights_uri,
                        adapter_name,
                    )
                except Exception:  # pragma: no cover
                    personalized_base_hypothesis = base_hypothesis
            base_scores.append(self.evaluator.compute_wer(reference, base_hypothesis))
            personalized_scores.append(
                self.evaluator.compute_wer(reference, personalized_base_hypothesis)
            )

        if not base_scores:
            return 1.0, 1.0
        return (
            sum(base_scores) / len(base_scores),
            sum(personalized_scores) / len(personalized_scores),
        )

    def train_user_adapter(self, user_id: UUID, job=None) -> AdapterTrainingResult:
        manifests = self.preprocessor.build_manifests(user_id)
        dataset_snapshot_version = manifests["snapshot_version"]
        adapter_version = self.build_adapter_version(user_id)
        if not self.settings.acoustic_personalization_enabled:
            raise RuntimeError("Acoustic adapter training is disabled; using base model fallback")

        acoustic_plan = self.acoustic_training.build_training_plan(
            user_id=user_id,
            adapter_version=adapter_version,
            dataset_snapshot_version=dataset_snapshot_version,
            manifests=manifests,
        )
        acoustic_plan_payload = acoustic_plan.payload
        acoustic_training_status = acoustic_plan.payload.get("execution_state", "planned")
        if not acoustic_plan.ready_for_execution:
            raise ValueError(
                "Not enough accepted clean data for NeMo adapter training; "
                "using base model fallback"
            )
        if not self.settings.acoustic_execute_training:
            raise RuntimeError(
                "Acoustic adapter execution is disabled; using base model fallback"
            )

        strategy = acoustic_plan.payload.get(
            "strategy",
            self.settings.acoustic_training_strategy,
        )
        if strategy != AdapterKind.NEMO_LINEAR_ADAPTER.value:
            raise AcousticAdapterTrainingError(
                f"Unsupported acoustic training strategy: {strategy}. "
                "Only nemo_linear_adapter is supported."
            )

        pending = self.adapters.create(
            user_id=user_id,
            base_model_version=self.settings.base_model_name,
            adapter_version=adapter_version,
            adapter_type=AdapterKind.NEMO_LINEAR_ADAPTER.value,
            status=AdapterStatus.TRAINING.value,
        )
        profile = self.voice_profiles.get_by_user_id(user_id)
        if profile is not None:
            self.voice_profiles.mark_refresh_training(profile, adapter_version)
        if job is not None:
            job.adapter_version = adapter_version
            job.dataset_snapshot_version = dataset_snapshot_version
            self.db.add(job)
        self.db.commit()

        artifact_dir = self.settings.storage_root / "adapters" / str(user_id) / adapter_version
        adapter_weights_uri = None
        adapter_name = None
        adapter_trainable_parameter_count = 0
        adapter_artifact_size_bytes = 0
        acoustic_training_report_uri = None
        train_minutes = 0.0
        try:
            adapter_result = self.acoustic_adapter_runtime.execute_training_plan(
                acoustic_plan.plan_uri
            )
            adapter_weights_uri = adapter_result.adapter_weights_uri
            adapter_name = adapter_result.adapter_name
            adapter_trainable_parameter_count = adapter_result.trainable_parameter_count
            adapter_artifact_size_bytes = adapter_result.artifact_size_bytes
            acoustic_training_status = adapter_result.status
            acoustic_training_report_uri = adapter_result.report_uri
            train_minutes = adapter_result.train_minutes
        except AcousticAdapterTrainingError:
            pending.status = AdapterStatus.FAILED.value
            if profile is not None:
                self.voice_profiles.mark_refresh_failed(profile)
            self.db.add(pending)
            self.db.commit()
            raise

        if not adapter_weights_uri or not adapter_name:
            pending.status = AdapterStatus.FAILED.value
            if profile is not None:
                self.voice_profiles.mark_refresh_failed(profile)
            self.db.add(pending)
            self.db.commit()
            raise RuntimeError("NeMo adapter training did not produce adapter weights")

        recordings = self.recordings.list_accepted_for_user(user_id)
        val_recordings = [r for r in recordings if r.split == SplitType.VAL.value]
        test_recordings = [r for r in recordings if r.split == SplitType.TEST.value]
        if not val_recordings:
            val_recordings = test_recordings or recordings
        if not test_recordings:
            test_recordings = val_recordings or recordings

        base_val_wer, personalized_val_wer = self._evaluate_recordings(
            val_recordings,
            adapter_weights_uri=adapter_weights_uri,
            adapter_name=adapter_name,
        )
        base_test_wer, personalized_test_wer = self._evaluate_recordings(
            test_recordings,
            adapter_weights_uri=adapter_weights_uri,
            adapter_name=adapter_name,
        )
        publish = self.should_publish(base_test_wer, personalized_test_wer)
        artifact = self.training_backend.train(
            adapter_version=adapter_version,
            base_model_name=self.settings.base_model_name,
            dataset_snapshot_version=dataset_snapshot_version,
            acoustic_plan_payload=acoustic_plan_payload,
            acoustic_training_plan_uri=acoustic_plan.plan_uri if acoustic_plan else None,
            adapter_weights_uri=adapter_weights_uri,
            adapter_name=adapter_name,
            adapter_trainable_parameter_count=adapter_trainable_parameter_count,
            adapter_artifact_size_bytes=adapter_artifact_size_bytes,
            acoustic_training_status=acoustic_training_status,
            acoustic_training_report_uri=acoustic_training_report_uri,
            train_minutes=train_minutes,
            base_val_wer=base_val_wer,
            personalized_val_wer=personalized_val_wer,
            base_test_wer=base_test_wer,
            personalized_test_wer=personalized_test_wer,
            published=publish,
            train_manifest=manifests["train"],
            val_manifest=manifests["val"],
            test_manifest=manifests["test"],
            output_dir=artifact_dir,
        )
        pending.adapter_uri = artifact.metadata_uri
        pending.adapter_type = artifact.adapter_kind
        pending.val_wer = personalized_val_wer
        pending.test_wer = personalized_test_wer
        pending.train_minutes = train_minutes
        pending.status = AdapterStatus.INACTIVE.value
        self.db.add(pending)

        if publish:
            self.adapters.deactivate_user_adapters(user_id)
            pending.status = AdapterStatus.ACTIVE.value
            if profile is not None:
                self.voice_profiles.update_active_adapter(profile, adapter_version)
            self.base_asr.clear_adapter_cache()
        else:
            pending.status = AdapterStatus.INACTIVE.value
        if profile is not None:
            refresh_payload = dict(job.result_payload or {}) if job is not None else {}
            self.voice_profiles.mark_refresh_completed(
                profile,
                adapter_version=adapter_version,
                published=publish,
                consumed_recordings=refresh_payload.get(
                    "accepted_since_last_adapter_refresh"
                ),
                consumed_audio_seconds=refresh_payload.get(
                    "accepted_audio_seconds_since_last_adapter_refresh"
                ),
            )
        self.db.commit()

        return AdapterTrainingResult(
            adapter_version=adapter_version,
            adapter_uri=artifact.metadata_uri,
            adapter_kind=artifact.adapter_kind,
            adapter_config_uri=artifact.adapter_config_uri,
            adapter_weights_uri=artifact.adapter_weights_uri,
            evaluation_report_uri=artifact.evaluation_report_uri,
            acoustic_training_plan_uri=acoustic_plan.plan_uri if acoustic_plan else None,
            acoustic_training_ready=acoustic_plan.ready_for_execution if acoustic_plan else False,
            acoustic_training_status=acoustic_training_status,
            acoustic_training_report_uri=acoustic_training_report_uri,
            train_minutes=train_minutes,
            val_wer=personalized_val_wer,
            test_wer=personalized_test_wer,
            published=publish,
            dataset_snapshot_version=dataset_snapshot_version,
        )

    def load_user_adapter_metadata(self, user_id: UUID) -> dict | None:
        adapter = self.adapters.get_active_for_user(user_id)
        if adapter is None or not adapter.adapter_uri:
            return None
        path = Path(adapter.adapter_uri)
        if not path.exists():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload.setdefault("adapter_version", adapter.adapter_version)
        return payload

    @staticmethod
    def resolve_adapter_weights_uri(metadata: dict | None) -> str | None:
        """Return the concrete local adapter weights path when one is available."""
        if metadata is None:
            return None
        acoustic_payload = metadata.get("acoustic_adapter", {})
        for candidate in (
            metadata.get("adapter_weights_uri"),
            metadata.get("artifacts", {}).get("adapter_weights_uri"),
            acoustic_payload.get("adapter", {}).get("weights_uri"),
            acoustic_payload.get("output", {}).get("adapter_weights_uri"),
        ):
            if candidate and Path(candidate).exists():
                return str(candidate)
        return None

    @staticmethod
    def resolve_adapter_name(metadata: dict | None) -> str | None:
        """Return the NeMo adapter name saved in metadata or derive it from the version."""
        if metadata is None:
            return None
        acoustic_payload = metadata.get("acoustic_adapter", {})
        adapter_payload = acoustic_payload.get("adapter", {})
        for candidate in (
            metadata.get("adapter_name"),
            metadata.get("artifacts", {}).get("adapter_name"),
            adapter_payload.get("name"),
        ):
            if candidate:
                return str(candidate)
        adapter_version = metadata.get("adapter_version")
        if not adapter_version:
            return None
        module_name = adapter_payload.get("module_name", "encoder")
        return build_nemo_adapter_name(str(adapter_version), module_name=str(module_name))
