import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from app.services.acoustic_training_service import AcousticTrainingService


def _recording(duration_seconds: float, split: str):
    return SimpleNamespace(duration_seconds=duration_seconds, split=split)


def test_acoustic_training_plan_is_ready_when_thresholds_are_met() -> None:
    service = AcousticTrainingService(None)
    user_id = uuid4()
    recordings = [_recording(10.0, "train") for _ in range(32)]
    recordings.extend(_recording(10.0, "val") for _ in range(4))
    recordings.extend(_recording(10.0, "test") for _ in range(4))
    service.recordings.list_accepted_for_user = lambda _: recordings  # type: ignore[method-assign]

    plan = service.build_training_plan(
        user_id=user_id,
        adapter_version="adapter-test",
        dataset_snapshot_version="snapshot-001",
        manifests={
            "train": "/tmp/train.jsonl",
            "val": "/tmp/val.jsonl",
            "test": "/tmp/test.jsonl",
        },
    )

    payload = json.loads(Path(plan.plan_uri).read_text(encoding="utf-8"))
    assert plan.ready_for_execution is True
    assert payload["execution_state"] == "ready_for_runtime_training"
    assert payload["readiness"]["accepted_recordings"] == 40
    assert payload["split_counts"] == {"train": 32, "val": 4, "test": 4}
    assert payload["strategy"] == "nemo_linear_adapter"
    assert payload["adapter"]["kind"] == "nemo_linear_adapter"
    assert payload["adapter"]["name"] == "encoder:adapter_test"
    assert payload["output"]["adapter_weights_uri"] == plan.expected_adapter_weights_uri
    assert plan.adapter_weights_uri is None


def test_acoustic_training_plan_is_blocked_when_data_is_insufficient() -> None:
    service = AcousticTrainingService(None)
    user_id = uuid4()
    recordings = [_recording(4.0, "train") for _ in range(10)]
    service.recordings.list_accepted_for_user = lambda _: recordings  # type: ignore[method-assign]

    plan = service.build_training_plan(
        user_id=user_id,
        adapter_version="adapter-test",
        dataset_snapshot_version="snapshot-001",
        manifests={
            "train": "/tmp/train.jsonl",
            "val": "/tmp/val.jsonl",
            "test": "/tmp/test.jsonl",
        },
    )

    payload = json.loads(Path(plan.plan_uri).read_text(encoding="utf-8"))
    assert plan.ready_for_execution is False
    assert payload["execution_state"] == "blocked_waiting_for_more_data"
    assert payload["readiness"]["missing_requirements"]
