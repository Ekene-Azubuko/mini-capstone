#!/usr/bin/env python
"""Probe whether the configured NeMo ASR model supports adapter-only training."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import torch
from omegaconf import OmegaConf

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings

try:
    from lightning.pytorch import Trainer
except Exception:  # pragma: no cover
    try:
        from pytorch_lightning import Trainer
    except Exception:  # pragma: no cover
        Trainer = None

try:
    from nemo.collections.asr.models import ASRModel
    from nemo.collections.common.parts.adapter_modules import LinearAdapterConfig
    from nemo.core.classes.mixins.adapter_mixins import AdapterModuleMixin
except Exception as exc:  # pragma: no cover
    ASRModel = None
    LinearAdapterConfig = None
    AdapterModuleMixin = None
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None


def parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-name", default=settings.base_model_name)
    parser.add_argument("--device", default=settings.base_model_device)
    parser.add_argument("--adapter-name", default="encoder:codex_probe")
    parser.add_argument("--adapter-dim", type=int, default=32)
    parser.add_argument("--adapter-dropout", type=float, default=0.0)
    parser.add_argument("--output-dir", default="var/research/nemo_adapter_probe")
    parser.add_argument("--train-manifest")
    parser.add_argument("--val-manifest")
    parser.add_argument("--train-steps", type=int, default=0)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--num-workers", type=int, default=0)
    parser.add_argument("--torch-num-threads", type=int, default=0)
    parser.add_argument(
        "--no-replace-compatible-modules",
        dest="replace_compatible_modules",
        action="store_false",
        help="Do not call NeMo's replace_adapter_compatible_modules() before adding the adapter.",
    )
    parser.set_defaults(replace_compatible_modules=True)
    return parser.parse_args()


def load_asr_model(model_name: str):
    source_path = Path(model_name)
    if source_path.exists() and source_path.suffix == ".nemo":
        return ASRModel.restore_from(restore_path=str(source_path))
    return ASRModel.from_pretrained(model_name=model_name)


def count_parameters(model) -> dict[str, int]:
    total = sum(parameter.numel() for parameter in model.parameters())
    trainable = sum(parameter.numel() for parameter in model.parameters() if parameter.requires_grad)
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


def describe_adapter_modules(model) -> list[dict[str, Any]]:
    modules: list[dict[str, Any]] = []
    for module_name in getattr(model, "adapter_module_names", []):
        if not module_name:
            continue
        module = getattr(model, module_name, None)
        modules.append(
            {
                "name": module_name,
                "exists": module is not None,
                "class": module.__class__.__name__ if module is not None else None,
                "implements_adapter_mixin": (
                    isinstance(module, AdapterModuleMixin) if module is not None else False
                ),
            }
        )
    return modules


def freeze_base_unfreeze_adapter(model) -> None:
    for parameter in model.parameters():
        parameter.requires_grad_(False)
    for name, parameter in model.named_parameters():
        if "adapter_layer" in name:
            parameter.requires_grad_(True)


def add_linear_adapter(model, *, adapter_name: str, adapter_dim: int, dropout: float) -> None:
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


def manifest_has_rows(path: str | None) -> bool:
    if not path:
        return False
    manifest_path = Path(path)
    if not manifest_path.exists():
        return False
    with manifest_path.open("r", encoding="utf-8") as handle:
        return any(line.strip() for line in handle)


def build_dataset_config(
    *,
    manifest_path: str,
    batch_size: int,
    shuffle: bool,
    num_workers: int,
) -> dict[str, Any]:
    settings = get_settings()
    return {
        "manifest_filepath": manifest_path,
        "sample_rate": settings.default_sample_rate,
        "batch_size": batch_size,
        "shuffle": shuffle,
        "num_workers": num_workers,
        "pin_memory": False,
        "trim_silence": False,
    }


def adapter_parameter_snapshot(model) -> dict[str, torch.Tensor]:
    return {
        name: parameter.detach().cpu().clone()
        for name, parameter in model.named_parameters()
        if "adapter_layer" in name
    }


def summarize_adapter_delta(
    before: dict[str, torch.Tensor],
    model,
) -> dict[str, Any]:
    changed_tensors = 0
    total_tensors = 0
    max_abs_delta = 0.0
    total_abs_delta = 0.0
    for name, parameter in model.named_parameters():
        if "adapter_layer" not in name or name not in before:
            continue
        total_tensors += 1
        delta = (parameter.detach().cpu() - before[name]).abs()
        tensor_max = float(delta.max().item()) if delta.numel() else 0.0
        tensor_sum = float(delta.sum().item()) if delta.numel() else 0.0
        if tensor_max > 0.0:
            changed_tensors += 1
        max_abs_delta = max(max_abs_delta, tensor_max)
        total_abs_delta += tensor_sum
    return {
        "adapter_tensors": total_tensors,
        "changed_adapter_tensors": changed_tensors,
        "max_abs_delta": max_abs_delta,
        "total_abs_delta": total_abs_delta,
    }


def run_training_smoke(model, args: argparse.Namespace) -> dict[str, Any]:
    if args.train_steps <= 0:
        return {"status": "skipped", "reason": "train_steps is 0"}
    if Trainer is None:
        return {"status": "skipped", "reason": "Lightning Trainer is unavailable"}
    if not manifest_has_rows(args.train_manifest):
        return {"status": "skipped", "reason": "train_manifest is missing or empty"}

    trainer = Trainer(
        accelerator="gpu" if str(args.device).startswith("cuda") else "cpu",
        devices=1,
        max_epochs=1,
        max_steps=args.train_steps,
        limit_train_batches=args.train_steps,
        limit_val_batches=0,
        logger=False,
        enable_checkpointing=False,
        enable_model_summary=False,
        enable_progress_bar=False,
        num_sanity_val_steps=0,
    )

    if hasattr(model, "set_trainer"):
        model.set_trainer(trainer)
    else:
        model.trainer = trainer

    model.setup_training_data(
        train_data_config=build_dataset_config(
            manifest_path=args.train_manifest,
            batch_size=args.batch_size,
            shuffle=True,
            num_workers=args.num_workers,
        )
    )
    if manifest_has_rows(args.val_manifest):
        model.setup_validation_data(
            val_data_config=build_dataset_config(
                manifest_path=args.val_manifest,
                batch_size=args.batch_size,
                shuffle=False,
                num_workers=args.num_workers,
            )
        )

    before_adapter_parameters = adapter_parameter_snapshot(model)
    start = time.perf_counter()
    trainer.fit(model)
    adapter_delta = summarize_adapter_delta(before_adapter_parameters, model)
    return {
        "status": "completed",
        "train_steps": args.train_steps,
        "elapsed_seconds": round(time.perf_counter() - start, 3),
        "adapter_delta": adapter_delta,
        "parameters_after_training": count_parameters(model),
    }


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "report.json"
    adapter_path = output_dir / "codex_probe_adapter.pt"

    if args.torch_num_threads > 0:
        torch.set_num_threads(args.torch_num_threads)

    report: dict[str, Any] = {
        "model_name": args.model_name,
        "device": args.device,
        "adapter_name": args.adapter_name,
        "adapter_dim": args.adapter_dim,
        "adapter_dropout": args.adapter_dropout,
        "output_dir": str(output_dir),
        "adapter_path": str(adapter_path),
        "train_manifest": args.train_manifest,
        "val_manifest": args.val_manifest,
        "status": "started",
    }

    if IMPORT_ERROR is not None or ASRModel is None:
        report.update(
            {
                "status": "failed",
                "stage": "import",
                "error": repr(IMPORT_ERROR),
            }
        )
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 1

    try:
        print(f"Loading NeMo model: {args.model_name}", file=sys.stderr)
        model = load_asr_model(args.model_name)
        if hasattr(model, "to"):
            model = model.to(torch.device(args.device))
        if hasattr(model, "eval"):
            model.eval()

        report["model_class"] = model.__class__.__name__
        report["encoder_class"] = getattr(model, "encoder", None).__class__.__name__
        report["adapter_module_names"] = list(getattr(model, "adapter_module_names", []))
        report["adapter_modules_before_replacement"] = describe_adapter_modules(model)
        report["parameters_before_adapter"] = count_parameters(model)

        if args.replace_compatible_modules and hasattr(model, "replace_adapter_compatible_modules"):
            print("Replacing adapter-compatible modules", file=sys.stderr)
            model.replace_adapter_compatible_modules(update_config=True, verbose=True)
        report["adapter_modules_after_replacement"] = describe_adapter_modules(model)

        print(f"Adding adapter: {args.adapter_name}", file=sys.stderr)
        add_linear_adapter(
            model,
            adapter_name=args.adapter_name,
            adapter_dim=args.adapter_dim,
            dropout=args.adapter_dropout,
        )
        report["adapter_available_after_add"] = bool(model.is_adapter_available())
        report["enabled_adapters_after_add"] = list(model.get_enabled_adapters())
        report["parameters_after_add"] = count_parameters(model)

        freeze_base_unfreeze_adapter(model)
        report["parameters_after_freeze"] = count_parameters(model)
        report["non_adapter_trainable_parameters"] = report["parameters_after_freeze"][
            "non_adapter_trainable"
        ]

        print(f"Saving adapter-only artifact: {adapter_path}", file=sys.stderr)
        model.save_adapters(str(adapter_path))
        report["adapter_artifact_exists"] = adapter_path.exists()
        report["adapter_artifact_size_bytes"] = adapter_path.stat().st_size if adapter_path.exists() else 0

        print("Restoring adapter into a fresh base model", file=sys.stderr)
        os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
        restored_model = load_asr_model(args.model_name)
        if hasattr(restored_model, "to"):
            restored_model = restored_model.to(torch.device(args.device))
        report["restored_adapter_modules_before_replacement"] = describe_adapter_modules(restored_model)
        if args.replace_compatible_modules and hasattr(restored_model, "replace_adapter_compatible_modules"):
            restored_model.replace_adapter_compatible_modules(update_config=True, verbose=True)
        report["restored_adapter_modules_after_replacement"] = describe_adapter_modules(restored_model)
        restored_model.load_adapters(str(adapter_path), map_location=args.device)
        restored_model.set_enabled_adapters(name=args.adapter_name, enabled=True)
        report["restored_model_class"] = restored_model.__class__.__name__
        report["restored_adapter_available"] = bool(restored_model.is_adapter_available())
        report["restored_enabled_adapters"] = list(restored_model.get_enabled_adapters())
        report["restored_parameters_after_load"] = count_parameters(restored_model)

        report["training_smoke"] = run_training_smoke(model, args)
        report["probe_success"] = (
            bool(report["adapter_module_names"])
            and report["adapter_available_after_add"]
            and report["parameters_after_add"]["adapter_total"] > 0
            and report["parameters_after_freeze"]["adapter_trainable"] > 0
            and report["non_adapter_trainable_parameters"] == 0
            and report["adapter_artifact_exists"]
            and report["restored_adapter_available"]
        )
        report["status"] = "completed" if report["probe_success"] else "failed"
        report["stage"] = "done"
    except Exception as exc:
        report.update(
            {
                "status": "failed",
                "stage": "exception",
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        )

    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report.get("probe_success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
