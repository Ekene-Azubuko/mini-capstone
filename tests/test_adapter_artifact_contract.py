import json
from pathlib import Path

import pytest

from app.models.enums import AdapterKind
from app.services.adapter_service import AdapterTrainingBackend


def _build_artifacts(
    tmp_path: Path,
    adapter_weights_uri: str,
    adapter_name: str,
    adapter_trainable_parameter_count: int = 0,
    adapter_artifact_size_bytes: int = 0,
):
    backend = AdapterTrainingBackend()
    return backend.train(
        adapter_version="adapter-test",
        base_model_name="stt_en_conformer_ctc_small",
        dataset_snapshot_version="snapshot-test",
        acoustic_plan_payload={
            "backend": "nemo_ctc_finetune",
            "execution_state": "trained",
            "adapter": {"module_name": "encoder", "name": adapter_name},
            "output": {"adapter_weights_uri": adapter_weights_uri},
        },
        acoustic_training_plan_uri=str(tmp_path / "acoustic_training_plan.json"),
        adapter_weights_uri=adapter_weights_uri,
        adapter_name=adapter_name,
        adapter_trainable_parameter_count=adapter_trainable_parameter_count,
        adapter_artifact_size_bytes=adapter_artifact_size_bytes,
        acoustic_training_status="trained",
        acoustic_training_report_uri=None,
        train_minutes=0.0,
        base_val_wer=0.4,
        personalized_val_wer=0.3,
        base_test_wer=0.5,
        personalized_test_wer=0.4,
        published=True,
        train_manifest="/tmp/train.jsonl",
        val_manifest="/tmp/val.jsonl",
        test_manifest="/tmp/test.jsonl",
        output_dir=tmp_path / "artifact",
    )


def test_adapter_artifact_contract_requires_nemo_adapter_weights(tmp_path: Path) -> None:
    backend = AdapterTrainingBackend()

    with pytest.raises(ValueError, match="NeMo linear adapter weights"):
        backend.train(
            adapter_version="adapter-test",
            base_model_name="stt_en_conformer_ctc_small",
            dataset_snapshot_version="snapshot-test",
            acoustic_plan_payload=None,
            acoustic_training_plan_uri=None,
            adapter_weights_uri="",
            adapter_name="",
            adapter_trainable_parameter_count=0,
            adapter_artifact_size_bytes=0,
            acoustic_training_status="blocked_waiting_for_more_data",
            acoustic_training_report_uri=None,
            train_minutes=0.0,
            base_val_wer=0.4,
            personalized_val_wer=0.3,
            base_test_wer=0.5,
            personalized_test_wer=0.4,
            published=False,
            train_manifest="/tmp/train.jsonl",
            val_manifest="/tmp/val.jsonl",
            test_manifest="/tmp/test.jsonl",
            output_dir=tmp_path / "artifact",
        )


def test_adapter_artifact_contract_marks_nemo_linear_adapter(tmp_path: Path) -> None:
    adapter_weights = tmp_path / "adapter_weights.pt"
    adapter_weights.write_text("fake adapter", encoding="utf-8")

    artifact = _build_artifacts(
        tmp_path,
        adapter_weights_uri=str(adapter_weights),
        adapter_name="encoder:adapter_test",
        adapter_trainable_parameter_count=123,
        adapter_artifact_size_bytes=adapter_weights.stat().st_size,
    )

    metadata = json.loads(Path(artifact.metadata_uri).read_text(encoding="utf-8"))
    config = json.loads(Path(artifact.adapter_config_uri).read_text(encoding="utf-8"))

    assert artifact.adapter_kind == AdapterKind.NEMO_LINEAR_ADAPTER.value
    assert artifact.adapter_weights_uri == str(adapter_weights)
    assert {path.name for path in Path(artifact.metadata_uri).parent.iterdir()} == {
        "adapter_config.json",
        "adapter_metadata.json",
        "evaluation_report.json",
    }
    assert metadata["adapter_kind"] == AdapterKind.NEMO_LINEAR_ADAPTER.value
    assert metadata["adapter_weights_uri"] == str(adapter_weights)
    assert metadata["adapter_name"] == "encoder:adapter_test"
    assert metadata["adapter_trainable_parameter_count"] == 123
    assert metadata["personalization_mode"] == "nemo_linear_adapter"
    assert metadata["fallback_behavior"]["fallback_path"] == "base_model"
    assert config["adapter_weights"]["format"] == "nemo_adapter_pt"
    assert config["adapter_weights"]["trainable_parameter_count"] == 123
    assert config["nemo_adapter"]["status"] == "trained"
    assert config["nemo_adapter"]["name"] == "encoder:adapter_test"
