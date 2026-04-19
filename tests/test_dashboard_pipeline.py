from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

from app.api.routes.dashboard import _pipeline, _refresh_window_stats, _training_activity


def test_pipeline_shows_unpublished_candidate_as_inactive_after_evaluation() -> None:
    recording = SimpleNamespace(
        accepted_for_training=True,
        created_at=None,
        sample_rate=16000,
        quality_score=0.9,
        split="train",
    )
    training_job = SimpleNamespace(
        status="succeeded",
        dataset_snapshot_version="snapshot-test",
        result_payload={
            "published": False,
            "acoustic_training_status": "trained",
        },
    )
    adapter_status = {
        "status": "collecting_data",
        "open_job_status": None,
        "active_adapter_version": "adapter-old",
        "published_adapter_version": "adapter-old",
        "job_id": None,
    }

    stages = {stage["id"]: stage for stage in _pipeline(recording, adapter_status, training_job)}

    assert stages["evaluation"]["status"] == "complete"
    assert stages["evaluation"]["meta"] == (
        "Candidate stayed inactive; current adapter or base model remains in use"
    )
    assert stages["published"]["status"] == "blocked"
    assert stages["published"]["meta"] == "adapter-old"


def test_pipeline_shows_base_model_when_first_candidate_is_not_published() -> None:
    recording = SimpleNamespace(
        accepted_for_training=True,
        created_at=None,
        sample_rate=16000,
        quality_score=0.9,
        split="train",
    )
    training_job = SimpleNamespace(
        status="succeeded",
        dataset_snapshot_version="snapshot-test",
        result_payload={
            "published": False,
            "acoustic_training_status": "trained",
        },
    )
    adapter_status = {
        "status": "collecting_data",
        "open_job_status": None,
        "active_adapter_version": None,
        "published_adapter_version": None,
        "job_id": None,
    }

    stages = {stage["id"]: stage for stage in _pipeline(recording, adapter_status, training_job)}

    assert stages["evaluation"]["status"] == "complete"
    assert stages["published"]["status"] == "blocked"
    assert stages["published"]["meta"] == "Base model remains active"


def test_refresh_window_stats_counts_only_after_latest_completed_refresh() -> None:
    refresh_started_at = datetime.now(UTC)
    profile = SimpleNamespace(last_adapter_refresh_completed_at=refresh_started_at)
    recordings = [
        SimpleNamespace(
            created_at=refresh_started_at - timedelta(seconds=5),
            review_status="rejected",
        ),
        SimpleNamespace(
            created_at=refresh_started_at + timedelta(seconds=5),
            review_status="rejected",
        ),
        SimpleNamespace(
            created_at=refresh_started_at + timedelta(seconds=10),
            review_status="accepted",
        ),
    ]
    adapter_status = {"accepted_since_last_adapter_refresh": 1}

    stats = _refresh_window_stats(recordings, profile, adapter_status)

    assert stats["accepted_recordings"] == 1
    assert stats["rejected_recordings"] == 1
    assert stats["attempted_recordings"] == 2


def test_training_activity_explains_queued_worker_state() -> None:
    activity = _training_activity(
        {"open_job_status": "queued", "job_id": "job-1"},
        training_job=None,
    )

    assert activity["label"] == "Worker waiting"
    assert activity["status"] == "queued"
    assert "worker service" in activity["detail"]


def test_training_activity_explains_finished_unpublished_job() -> None:
    job = SimpleNamespace(
        id=uuid4(),
        status="succeeded",
        finished_at=datetime.now(UTC),
        result_payload={"published": False},
    )

    activity = _training_activity({"status": "collecting_data"}, job)

    assert activity["label"] == "Worker finished"
    assert activity["status"] == "collecting_data"
    assert "stayed inactive" in activity["detail"]
