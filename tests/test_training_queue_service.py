from types import SimpleNamespace
from uuid import uuid4

from app.models.enums import JobStatus
from app.services.training_queue_service import TrainingQueueService


class _FakeRedis:
    def __init__(self) -> None:
        self.items: list[str] = []

    def rpush(self, queue_name: str, value: str) -> None:
        self.items.append(value)

    def blpop(self, queue_name: str, timeout: int):
        if not self.items:
            return None
        return queue_name, self.items.pop(0)

    def llen(self, queue_name: str) -> int:
        return len(self.items)


class _FakeDB:
    def add(self, value) -> None:
        return None

    def commit(self) -> None:
        return None

    def refresh(self, value) -> None:
        return None


def test_enqueue_job_marks_status_and_pushes_to_redis() -> None:
    service = TrainingQueueService(_FakeDB())
    job = SimpleNamespace(id=uuid4(), status=JobStatus.PENDING.value, result_payload={})
    service.jobs.get = lambda job_id: job  # type: ignore[method-assign]
    service.redis = _FakeRedis()

    queued = service.enqueue_job(job.id)

    assert queued.status == JobStatus.QUEUED.value
    assert service.redis.items == [str(job.id)]
    assert queued.result_payload["queue_name"] == service.queue_name


def test_dequeue_job_id_returns_uuid() -> None:
    service = TrainingQueueService(_FakeDB())
    service.redis = _FakeRedis()
    expected = uuid4()
    service.redis.items.append(str(expected))

    result = service.dequeue_job_id(block_seconds=0)

    assert result == expected


def test_enqueue_job_rejects_dead_letter_job() -> None:
    service = TrainingQueueService(_FakeDB())
    job = SimpleNamespace(id=uuid4(), status=JobStatus.DEAD_LETTER.value, result_payload={})
    service.jobs.get = lambda job_id: job  # type: ignore[method-assign]
    service.redis = _FakeRedis()

    try:
        service.enqueue_job(job.id)
    except ValueError as exc:
        assert "dead-letter" in str(exc)
    else:
        raise AssertionError("Expected dead-letter jobs to be rejected")
