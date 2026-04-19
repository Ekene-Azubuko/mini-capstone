"""Shared enums used by ORM models."""

from enum import StrEnum


class EnrollmentStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    FAILED = "failed"


class PromptType(StrEnum):
    SCRIPTED = "scripted"
    DOMAIN_SPECIFIC = "domain_specific"
    SPONTANEOUS = "spontaneous"


class SplitType(StrEnum):
    TRAIN = "train"
    VAL = "val"
    TEST = "test"
    UNASSIGNED = "unassigned"


class AdapterStatus(StrEnum):
    TRAINING = "training"
    ACTIVE = "active"
    INACTIVE = "inactive"
    FAILED = "failed"


class AdapterKind(StrEnum):
    NEMO_LINEAR_ADAPTER = "nemo_linear_adapter"


class RecordingReviewStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class SessionStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class JobStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    RETRYING = "retrying"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"


class JobType(StrEnum):
    ADAPTER_TRAINING = "adapter_training"


class AdapterRefreshState(StrEnum):
    COLLECTING_DATA = "collecting_data"
    QUEUED = "queued"
    TRAINING = "training"
    EVALUATING = "evaluating"
    PUBLISHED = "published"
    BLOCKED = "blocked"
    FAILED = "failed"
