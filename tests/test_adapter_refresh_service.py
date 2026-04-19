from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import AdapterRefreshState, JobStatus
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.services.adapter_refresh_service import AdapterRefreshService


class _FakeDB:
    def add(self, value) -> None:
        return None

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        return None

    def refresh(self, value) -> None:
        return None


def _profile(**overrides):
    payload = {
        "active_adapter_version": None,
        "previous_active_adapter_version": None,
        "candidate_adapter_version": None,
        "published_adapter_version": None,
        "training_status": AdapterRefreshState.COLLECTING_DATA.value,
        "accepted_recordings_since_last_adapter_refresh": 0,
        "accepted_audio_seconds_since_last_adapter_refresh": 0.0,
        "last_adapter_refresh_queued_at": None,
        "last_adapter_refresh_completed_at": None,
    }
    payload.update(overrides)
    return SimpleNamespace(**payload)


def _service(profile, *, summary: dict, open_job=None) -> AdapterRefreshService:
    service = AdapterRefreshService(_FakeDB())
    service.voice_profiles.get_by_user_id = lambda user_id: profile  # type: ignore[method-assign]
    service.recordings.accepted_training_summary = lambda user_id: summary  # type: ignore[method-assign]
    service.jobs.get_open_adapter_job_for_user = lambda user_id: open_job  # type: ignore[method-assign]
    return service


def test_accepted_clip_keeps_collecting_until_total_thresholds_are_met() -> None:
    profile = _profile()
    service = _service(
        profile,
        summary={"accepted_recordings": 5, "accepted_audio_seconds": 25.0},
    )

    result = service.record_accepted_clip_and_maybe_enqueue(
        user_id=uuid4(),
        duration_seconds=5.0,
    )

    assert result.enqueued is False
    assert result.status == AdapterRefreshState.COLLECTING_DATA.value
    assert result.reason == "waiting_for_total_accepted_recordings"
    assert profile.accepted_recordings_since_last_adapter_refresh == 1
    assert profile.accepted_audio_seconds_since_last_adapter_refresh == 5.0


def test_accepted_clip_enqueues_when_refresh_thresholds_are_met() -> None:
    profile = _profile(
        accepted_recordings_since_last_adapter_refresh=9,
        accepted_audio_seconds_since_last_adapter_refresh=55.0,
    )
    service = _service(
        profile,
        summary={"accepted_recordings": 40, "accepted_audio_seconds": 320.0},
    )
    job = SimpleNamespace(id=uuid4(), status=JobStatus.PENDING.value, result_payload={})
    created_payloads = []

    def create_job(user_id, *, trigger: str, result_payload: dict):
        created_payloads.append((trigger, result_payload))
        return job

    def enqueue_job(job_id):
        job.status = JobStatus.QUEUED.value
        return job

    service.training_jobs.create_adapter_training_job = create_job  # type: ignore[method-assign]
    service.queue.enqueue_job = enqueue_job  # type: ignore[method-assign]

    result = service.record_accepted_clip_and_maybe_enqueue(
        user_id=uuid4(),
        duration_seconds=10.0,
    )

    assert result.enqueued is True
    assert result.job_id == str(job.id)
    assert result.status == AdapterRefreshState.QUEUED.value
    assert result.reason == "threshold_reached"
    assert profile.accepted_recordings_since_last_adapter_refresh == 10
    assert profile.accepted_audio_seconds_since_last_adapter_refresh == 65.0
    assert created_payloads[0][0] == "accepted_clip_threshold"
    assert created_payloads[0][1]["accepted_recordings"] == 40


def test_accepted_clip_does_not_enqueue_when_job_is_already_open() -> None:
    profile = _profile()
    open_job = SimpleNamespace(id=uuid4(), status=JobStatus.QUEUED.value)
    service = _service(
        profile,
        summary={"accepted_recordings": 40, "accepted_audio_seconds": 320.0},
        open_job=open_job,
    )

    result = service.record_accepted_clip_and_maybe_enqueue(
        user_id=uuid4(),
        duration_seconds=5.0,
    )

    assert result.enqueued is False
    assert result.job_id == str(open_job.id)
    assert result.status == AdapterRefreshState.QUEUED.value
    assert result.reason == "training_job_already_queued"


def test_completed_refresh_preserves_clips_accepted_after_job_was_queued() -> None:
    profile = _profile(
        accepted_recordings_since_last_adapter_refresh=12,
        accepted_audio_seconds_since_last_adapter_refresh=80.0,
    )
    repository = VoiceProfileRepository(_FakeDB())

    repository.mark_refresh_completed(
        profile,
        adapter_version="adapter-test",
        published=True,
        consumed_recordings=10,
        consumed_audio_seconds=60.0,
    )

    assert profile.accepted_recordings_since_last_adapter_refresh == 2
    assert profile.accepted_audio_seconds_since_last_adapter_refresh == 20.0
    assert profile.published_adapter_version == "adapter-test"
    assert profile.training_status == AdapterRefreshState.PUBLISHED.value
