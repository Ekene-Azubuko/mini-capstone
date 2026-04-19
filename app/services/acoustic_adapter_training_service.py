"""Runtime execution for NeMo adapter-only acoustic training."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.models.enums import AdapterKind
from app.services.acoustic_adapter_utils import build_nemo_adapter_name

try:
    import torch
except Exception:  # pragma: no cover
    torch = None

try:
    from nemo.collections.asr.models import ASRModel
    from nemo.collections.common.parts.adapter_modules import LinearAdapterConfig
except Exception:  # pragma: no cover
    ASRModel = None
    LinearAdapterConfig = None

try:  # pragma: no cover
    from lightning.pytorch import Trainer
except Exception:  # pragma: no cover
    try:
        from pytorch_lightning import Trainer
    except Exception:  # pragma: no cover
        Trainer = None

try:  # pragma: no cover
    from omegaconf import OmegaConf, open_dict
except Exception:  # pragma: no cover
    OmegaConf = None
    open_dict = None


class AcousticAdapterTrainingError(RuntimeError):
    """Raised when a NeMo adapter-only training run cannot be completed."""


@dataclass(slots=True)
class AcousticAdapterTrainingResult:
    """Result of attempting to execute one adapter-only training plan."""

    status: str
    adapter_weights_uri: str | None
    adapter_name: str | None
    train_minutes: float
    report_uri: str
    trainable_parameter_count: int
    artifact_size_bytes: int
    details: dict[str, Any]


@dataclass(slots=True)
class _RuntimeResult:
    adapter_weights_uri: str
    adapter_name: str
    trainable_parameter_count: int
    artifact_size_bytes: int
    parameter_counts: dict[str, int]


class AcousticAdapterTrainingService:
    """Execute a NeMo linear-adapter training run from an acoustic training plan."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def execute_training_plan(self, plan_uri: str) -> AcousticAdapterTrainingResult:
        """Load, validate, and execute a persisted adapter-only acoustic training plan."""
        plan_path = Path(plan_uri)
        if not plan_path.exists():
            raise AcousticAdapterTrainingError(f"Acoustic training plan not found at {plan_uri}")

        payload = json.loads(plan_path.read_text(encoding="utf-8"))
        output_dir = Path(payload["output"]["artifact_dir"])
        output_dir.mkdir(parents=True, exist_ok=True)
        report_path = output_dir / "acoustic_adapter_training_report.json"
        adapter_name = self._adapter_name(payload)

        if payload.get("execution_state") != "ready_for_runtime_training":
            details = {
                "status": "skipped",
                "reason": payload.get("execution_state", "not_ready"),
                "adapter_kind": AdapterKind.NEMO_LINEAR_ADAPTER.value,
                "adapter_name": adapter_name,
                "adapter_weights_uri": None,
                "plan_uri": plan_uri,
            }
            self._write_report(report_path, details)
            return AcousticAdapterTrainingResult(
                status="skipped",
                adapter_weights_uri=None,
                adapter_name=adapter_name,
                train_minutes=0.0,
                report_uri=str(report_path),
                trainable_parameter_count=0,
                artifact_size_bytes=0,
                details=details,
            )

        backend = payload.get("backend")
        if backend != "nemo_ctc_finetune":
            raise AcousticAdapterTrainingError(f"Unsupported acoustic training backend: {backend}")

        strategy = payload.get("strategy")
        if strategy != AdapterKind.NEMO_LINEAR_ADAPTER.value:
            raise AcousticAdapterTrainingError(f"Unsupported adapter training strategy: {strategy}")

        start = time.perf_counter()
        try:
            runtime_result = self._run_nemo_adapter_training(payload)
        except Exception as exc:
            details = {
                "status": "failed",
                "backend": backend,
                "strategy": strategy,
                "plan_uri": plan_uri,
                "adapter_kind": AdapterKind.NEMO_LINEAR_ADAPTER.value,
                "adapter_name": adapter_name,
                "error": str(exc),
            }
            self._write_report(report_path, details)
            raise AcousticAdapterTrainingError(str(exc)) from exc

        train_minutes = (time.perf_counter() - start) / 60.0
        details = {
            "status": "completed",
            "backend": backend,
            "strategy": strategy,
            "plan_uri": plan_uri,
            "adapter_kind": AdapterKind.NEMO_LINEAR_ADAPTER.value,
            "adapter_name": runtime_result.adapter_name,
            "adapter_weights_uri": runtime_result.adapter_weights_uri,
            "trainable_parameter_count": runtime_result.trainable_parameter_count,
            "artifact_size_bytes": runtime_result.artifact_size_bytes,
            "parameter_counts": runtime_result.parameter_counts,
            "train_minutes": train_minutes,
        }
        self._write_report(report_path, details)
        return AcousticAdapterTrainingResult(
            status="completed",
            adapter_weights_uri=runtime_result.adapter_weights_uri,
            adapter_name=runtime_result.adapter_name,
            train_minutes=train_minutes,
            report_uri=str(report_path),
            trainable_parameter_count=runtime_result.trainable_parameter_count,
            artifact_size_bytes=runtime_result.artifact_size_bytes,
            details=details,
        )

    def _run_nemo_adapter_training(self, payload: dict[str, Any]) -> _RuntimeResult:
        """Run one NeMo adapter-only CTC training job from a persisted plan."""
        if ASRModel is None:
            raise AcousticAdapterTrainingError("NeMo ASRModel is unavailable in this environment")
        if LinearAdapterConfig is None or OmegaConf is None:
            raise AcousticAdapterTrainingError("NeMo linear adapter config is unavailable")
        if Trainer is None:
            raise AcousticAdapterTrainingError("PyTorch Lightning trainer is unavailable")

        manifests = payload["manifests"]
        train_manifest = manifests["train"]
        val_manifest = manifests["val"]
        output = payload["output"]
        adapter_weights_uri = output.get("adapter_weights_uri") or str(
            Path(output["artifact_dir"]) / self.settings.acoustic_adapter_filename
        )
        base_model_name = payload["base_model_name"]
        adapter_name = self._adapter_name(payload)
        hyperparameters = payload.get("hyperparameters", {})
        batch_size = int(hyperparameters.get("batch_size", self.settings.acoustic_batch_size))
        max_epochs = int(hyperparameters.get("max_epochs", self.settings.acoustic_max_epochs))
        learning_rate = float(
            hyperparameters.get("learning_rate", self.settings.acoustic_learning_rate)
        )
        num_workers = int(hyperparameters.get("num_workers", self.settings.acoustic_num_workers))
        pin_memory = bool(hyperparameters.get("pin_memory", self.settings.acoustic_pin_memory))
        trim_silence = bool(
            hyperparameters.get("trim_silence", self.settings.acoustic_trim_silence)
        )
        adapter_dim = int(hyperparameters.get("adapter_dim", self.settings.acoustic_adapter_dim))
        adapter_dropout = float(
            hyperparameters.get("adapter_dropout", self.settings.acoustic_adapter_dropout)
        )

        model = self._load_base_model(base_model_name)
        model = self._prepare_model(model)
        self._replace_adapter_compatible_modules(model)
        self._add_linear_adapter(
            model,
            adapter_name=adapter_name,
            adapter_dim=adapter_dim,
            dropout=adapter_dropout,
        )
        self._freeze_base_unfreeze_adapter(model)
        trainable_parameter_count = self._count_parameters(model)["adapter_trainable"]

        trainer = self._build_trainer(Path(adapter_weights_uri).parent, max_epochs=max_epochs)
        self._attach_trainer(model, trainer)
        self._configure_datasets(
            model,
            train_manifest=train_manifest,
            val_manifest=val_manifest,
            batch_size=batch_size,
            num_workers=num_workers,
            pin_memory=pin_memory,
            trim_silence=trim_silence,
        )
        self._set_learning_rate(model, learning_rate)
        trainer.fit(model)

        adapter_weights_path = Path(adapter_weights_uri)
        adapter_weights_path.parent.mkdir(parents=True, exist_ok=True)
        model.save_adapters(str(adapter_weights_path))
        artifact_size_bytes = (
            adapter_weights_path.stat().st_size if adapter_weights_path.exists() else 0
        )
        return _RuntimeResult(
            adapter_weights_uri=str(adapter_weights_path),
            adapter_name=adapter_name,
            trainable_parameter_count=trainable_parameter_count,
            artifact_size_bytes=artifact_size_bytes,
            parameter_counts=self._count_parameters(model),
        )

    def _adapter_name(self, payload: dict[str, Any]) -> str:
        adapter_payload = payload.get("adapter", {})
        configured_name = adapter_payload.get("name")
        if configured_name:
            return str(configured_name)
        module_name = str(
            adapter_payload.get("module_name", self.settings.acoustic_adapter_module_name)
        )
        return build_nemo_adapter_name(str(payload["adapter_version"]), module_name=module_name)

    def _prepare_model(self, model):
        if torch is None:
            return model
        if hasattr(model, "to"):
            model = model.to(torch.device(self.settings.base_model_device))
        if hasattr(model, "eval"):
            model.eval()
        return model

    def _load_base_model(self, base_model_name: str):
        source_path = Path(base_model_name)
        if source_path.exists() and source_path.suffix == ".nemo":
            return ASRModel.restore_from(restore_path=str(source_path))
        return ASRModel.from_pretrained(model_name=base_model_name)

    @staticmethod
    def _replace_adapter_compatible_modules(model) -> None:
        if not hasattr(model, "replace_adapter_compatible_modules"):
            raise AcousticAdapterTrainingError(
                "NeMo model does not expose replace_adapter_compatible_modules()"
            )
        model.replace_adapter_compatible_modules(update_config=True, verbose=True)

    @staticmethod
    def _add_linear_adapter(
        model,
        *,
        adapter_name: str,
        adapter_dim: int,
        dropout: float,
    ) -> None:
        cfg = OmegaConf.structured(
            LinearAdapterConfig(
                in_features=1,
                dim=adapter_dim,
                dropout=dropout,
            )
        )
        OmegaConf.set_struct(cfg, False)
        model.add_adapter(name=adapter_name, cfg=cfg)
        model.set_enabled_adapters(name=adapter_name, enabled=True)

    @staticmethod
    def _freeze_base_unfreeze_adapter(model) -> None:
        for parameter in model.parameters():
            parameter.requires_grad_(False)
        for name, parameter in model.named_parameters():
            if "adapter_layer" in name:
                parameter.requires_grad_(True)

    @staticmethod
    def _count_parameters(model) -> dict[str, int]:
        total = sum(parameter.numel() for parameter in model.parameters())
        trainable = sum(
            parameter.numel() for parameter in model.parameters() if parameter.requires_grad
        )
        adapter_total = sum(
            parameter.numel()
            for name, parameter in model.named_parameters()
            if "adapter_layer" in name
        )
        adapter_trainable = sum(
            parameter.numel()
            for name, parameter in model.named_parameters()
            if "adapter_layer" in name and parameter.requires_grad
        )
        non_adapter_trainable = sum(
            parameter.numel()
            for name, parameter in model.named_parameters()
            if "adapter_layer" not in name and parameter.requires_grad
        )
        return {
            "total": int(total),
            "trainable": int(trainable),
            "adapter_total": int(adapter_total),
            "adapter_trainable": int(adapter_trainable),
            "non_adapter_trainable": int(non_adapter_trainable),
        }

    def _build_trainer(self, output_dir: Path, *, max_epochs: int):
        accelerator = "gpu" if self.settings.base_model_device.startswith("cuda") else "cpu"
        return Trainer(
            accelerator=accelerator,
            devices=1,
            max_epochs=max_epochs,
            logger=False,
            enable_checkpointing=False,
            enable_model_summary=False,
            enable_progress_bar=False,
            num_sanity_val_steps=0,
            default_root_dir=str(output_dir / "lightning_adapter"),
        )

    def _configure_datasets(
        self,
        model,
        *,
        train_manifest: str,
        val_manifest: str,
        batch_size: int,
        num_workers: int,
        pin_memory: bool,
        trim_silence: bool,
    ) -> None:
        train_config = self._build_dataset_config(
            train_manifest,
            batch_size=batch_size,
            shuffle=True,
            num_workers=num_workers,
            pin_memory=pin_memory,
            trim_silence=trim_silence,
        )
        val_config = self._build_dataset_config(
            val_manifest,
            batch_size=batch_size,
            shuffle=False,
            num_workers=num_workers,
            pin_memory=pin_memory,
            trim_silence=trim_silence,
        )
        try:
            model.setup_training_data(train_data_config=train_config)
        except TypeError:  # pragma: no cover
            model.setup_training_data(train_config)
        try:
            model.setup_validation_data(val_data_config=val_config)
        except TypeError:  # pragma: no cover
            model.setup_validation_data(val_config)

    def _build_dataset_config(
        self,
        manifest_path: str,
        *,
        batch_size: int,
        shuffle: bool,
        num_workers: int,
        pin_memory: bool,
        trim_silence: bool,
    ) -> dict[str, Any]:
        return {
            "manifest_filepath": manifest_path,
            "sample_rate": self.settings.default_sample_rate,
            "batch_size": batch_size,
            "shuffle": shuffle,
            "num_workers": num_workers,
            "pin_memory": pin_memory,
            "trim_silence": trim_silence,
        }

    @staticmethod
    def _attach_trainer(model, trainer) -> None:
        if hasattr(model, "set_trainer"):
            model.set_trainer(trainer)
        else:  # pragma: no cover
            model.trainer = trainer

    @staticmethod
    def _set_learning_rate(model, learning_rate: float) -> None:
        cfg = getattr(model, "cfg", None)
        optim_cfg = getattr(cfg, "optim", None) if cfg is not None else None
        if optim_cfg is None:
            return
        try:
            if open_dict is not None:
                with open_dict(optim_cfg):
                    optim_cfg.lr = learning_rate
            elif hasattr(optim_cfg, "lr"):
                optim_cfg.lr = learning_rate
            elif isinstance(optim_cfg, dict):
                optim_cfg["lr"] = learning_rate
        except Exception:  # pragma: no cover
            return

    @staticmethod
    def _write_report(path: Path, payload: dict[str, Any]) -> None:
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
