from types import SimpleNamespace
from uuid import uuid4

from app.core.config import get_settings
from app.models.enums import AdapterKind, AdapterRefreshState, AdapterStatus, SplitType
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.services.adapter_service import AdapterService


class _FakeDB:
    def add(self, value) -> None:
        return None

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        return None


class _FakeAdapterRepository:
    def __init__(self) -> None:
        self.created = []
        self.deactivate_calls = 0

    def create(self, **kwargs):
        adapter = SimpleNamespace(**kwargs)
        adapter.adapter_uri = None
        adapter.val_wer = None
        adapter.test_wer = None
        adapter.train_minutes = 0.0
        self.created.append(adapter)
        return adapter

    def deactivate_user_adapters(self, user_id) -> None:
        self.deactivate_calls += 1


class _FakeTrainingBackend:
    def __init__(self) -> None:
        self.publish_values = []

    def train(self, **kwargs):
        self.publish_values.append(kwargs["published"])
        return SimpleNamespace(
            metadata_uri="/tmp/adapter_metadata.json",
            adapter_kind=AdapterKind.NEMO_LINEAR_ADAPTER.value,
            adapter_config_uri="/tmp/adapter_config.json",
            adapter_weights_uri=kwargs["adapter_weights_uri"],
            evaluation_report_uri="/tmp/evaluation_report.json",
        )


def _recording(split: str):
    return SimpleNamespace(split=split)


def _build_service(*, profile, publish: bool) -> tuple[AdapterService, _FakeAdapterRepository]:
    service = AdapterService.__new__(AdapterService)
    service.db = _FakeDB()
    service.settings = get_settings()
    service.adapters = _FakeAdapterRepository()
    service.voice_profiles = VoiceProfileRepository(service.db)
    service.preprocessor = SimpleNamespace(
        build_manifests=lambda user_id: {
            "snapshot_version": "snapshot-test",
            "train": "/tmp/train.jsonl",
            "val": "/tmp/val.jsonl",
            "test": "/tmp/test.jsonl",
        }
    )
    service.acoustic_training = SimpleNamespace(
        build_training_plan=lambda **kwargs: SimpleNamespace(
            payload={
                "execution_state": "ready_for_runtime_training",
                "strategy": AdapterKind.NEMO_LINEAR_ADAPTER.value,
            },
            ready_for_execution=True,
            plan_uri="/tmp/acoustic_training_plan.json",
        )
    )
    service.acoustic_adapter_runtime = SimpleNamespace(
        execute_training_plan=lambda plan_uri: SimpleNamespace(
            adapter_weights_uri="/tmp/adapter_weights.pt",
            adapter_name="encoder:adapter_test",
            trainable_parameter_count=128,
            artifact_size_bytes=2048,
            status="trained",
            report_uri="/tmp/acoustic_training_report.json",
            train_minutes=0.5,
        )
    )
    service.training_backend = _FakeTrainingBackend()
    service.recordings = SimpleNamespace(
        list_accepted_for_user=lambda user_id: [
            _recording(SplitType.TRAIN.value),
            _recording(SplitType.VAL.value),
            _recording(SplitType.TEST.value),
        ]
    )
    service.base_asr = SimpleNamespace(clear_adapter_cache=lambda: None)
    service.build_adapter_version = lambda user_id: "adapter-new"
    service._evaluate_recordings = lambda *args, **kwargs: (0.2, 0.2)
    service.should_publish = lambda base_test_wer, personalized_test_wer: publish
    service.voice_profiles.get_by_user_id = lambda user_id: profile
    return service, service.adapters


def _profile(*, active_adapter_version: str | None):
    return SimpleNamespace(
        active_adapter_version=active_adapter_version,
        previous_active_adapter_version=None,
        candidate_adapter_version=None,
        published_adapter_version=active_adapter_version,
        training_status=AdapterRefreshState.COLLECTING_DATA.value,
        accepted_recordings_since_last_adapter_refresh=10,
        accepted_audio_seconds_since_last_adapter_refresh=65.0,
        last_adapter_refresh_queued_at=None,
        last_adapter_refresh_completed_at=None,
    )


def _job():
    return SimpleNamespace(
        result_payload={
            "accepted_since_last_adapter_refresh": 10,
            "accepted_audio_seconds_since_last_adapter_refresh": 65.0,
        },
        adapter_version=None,
        dataset_snapshot_version=None,
    )


def test_published_candidate_replaces_the_current_active_adapter() -> None:
    profile = _profile(active_adapter_version="adapter-old")
    service, adapters = _build_service(profile=profile, publish=True)

    result = service.train_user_adapter(uuid4(), job=_job())

    assert result.published is True
    assert adapters.deactivate_calls == 1
    assert adapters.created[0].status == AdapterStatus.ACTIVE.value
    assert profile.previous_active_adapter_version == "adapter-old"
    assert profile.active_adapter_version == "adapter-new"
    assert profile.published_adapter_version == "adapter-new"
    assert profile.training_status == AdapterRefreshState.PUBLISHED.value


def test_unpublished_candidate_keeps_the_current_active_adapter() -> None:
    profile = _profile(active_adapter_version="adapter-old")
    service, adapters = _build_service(profile=profile, publish=False)

    result = service.train_user_adapter(uuid4(), job=_job())

    assert result.published is False
    assert adapters.deactivate_calls == 0
    assert adapters.created[0].status == AdapterStatus.INACTIVE.value
    assert profile.previous_active_adapter_version == "adapter-old"
    assert profile.candidate_adapter_version == "adapter-new"
    assert profile.active_adapter_version == "adapter-old"
    assert profile.published_adapter_version == "adapter-old"
    assert profile.training_status == AdapterRefreshState.COLLECTING_DATA.value


def test_unpublished_first_candidate_leaves_user_on_base_model() -> None:
    profile = _profile(active_adapter_version=None)
    service, adapters = _build_service(profile=profile, publish=False)

    result = service.train_user_adapter(uuid4(), job=_job())

    assert result.published is False
    assert adapters.deactivate_calls == 0
    assert adapters.created[0].status == AdapterStatus.INACTIVE.value
    assert profile.active_adapter_version is None
    assert profile.published_adapter_version is None
    assert profile.training_status == AdapterRefreshState.COLLECTING_DATA.value
