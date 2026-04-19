"""Backend snapshot route for the React Voice Learning Dashboard."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.adapter import Adapter
from app.models.inference_log import InferenceLog
from app.models.training_job import TrainingJob
from app.repositories.recording_repository import RecordingRepository
from app.repositories.training_job_repository import TrainingJobRepository
from app.repositories.user_repository import UserRepository
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.schemas.adapter import TrainingJobRead
from app.schemas.enrollment import EnrollmentPromptRead, EnrollmentSessionRead
from app.schemas.recording import RecordingRead
from app.schemas.user import UserRead, VoiceProfileRead
from app.services.adapter_refresh_service import AdapterRefreshService
from app.services.enrollment_session_service import EnrollmentSessionService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/{user_id}")
def get_dashboard_snapshot(  # noqa: B008
    user_id: UUID,
    db: Session = Depends(get_db_session),  # noqa: B008
) -> dict:
    """Return all persisted data needed by the React dashboard first screen."""
    settings = get_settings()
    user = UserRepository(db).get(user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    profiles = VoiceProfileRepository(db)
    profile = profiles.get_by_user_id(user_id)
    if profile is None:
        profile = profiles.create(
            user_id=user_id,
            base_model_version=settings.base_model_name,
            enrollment_status="pending",
        )
        db.commit()
        db.refresh(profile)

    session, prompts = _get_or_create_prompt_session(db, user_id)
    adapter_status = AdapterRefreshService(db).get_refresh_status(user_id)
    enrollment_progress = EnrollmentSessionService(db).get_progress(user_id)
    recordings = RecordingRepository(db).list_for_user(user_id)
    latest_recording = recordings[-1] if recordings else None
    open_job = TrainingJobRepository(db).get_open_adapter_job_for_user(user_id)
    latest_job = open_job or _latest_training_job(db, user_id)
    latest_inference = _latest_inference(db, user_id)
    adapters = _list_user_adapters(db, user_id)

    return {
        "user": UserRead.model_validate(user),
        "session": EnrollmentSessionRead.model_validate(session),
        "promptBatch": [EnrollmentPromptRead.model_validate(prompt) for prompt in prompts],
        "voiceProfile": VoiceProfileRead.model_validate(profile),
        "adapterStatus": adapter_status,
        "enrollmentProgress": enrollment_progress,
        "refreshWindow": _refresh_window_stats(recordings, profile, adapter_status),
        "trainingActivity": _training_activity(adapter_status, latest_job),
        "promptCoverage": _prompt_coverage(enrollment_progress, adapter_status),
        "latestRecording": (
            RecordingRead.model_validate(latest_recording) if latest_recording else None
        ),
        "trainingJob": TrainingJobRead.model_validate(latest_job) if latest_job else None,
        "inferenceProof": _inference_proof(latest_inference, profile),
        "artifacts": _artifact_summary(latest_job),
        "systemSummary": _system_summary(settings),
        "performance": _performance_summary(recordings, adapters, adapter_status),
        "pipeline": _pipeline(latest_recording, adapter_status, latest_job),
    }


def _get_or_create_prompt_session(db: Session, user_id: UUID):
    service = EnrollmentSessionService(db)
    active_session = service.sessions.get_active_for_user(user_id)
    if active_session is None:
        return service.start_session(
            user_id=user_id,
            prompt_count=4,
            include_templates=False,
            pack_id=None,
        )

    prompts = service.peek_prompt_batch(
        active_session,
        prompt_count=4,
        include_templates=False,
    )
    if prompts:
        db.commit()
        db.refresh(active_session)
        return active_session, prompts
    return service.next_batch(
        user_id=user_id,
        session_id=active_session.id,
        prompt_count=4,
        include_templates=False,
    )


def _latest_training_job(db: Session, user_id: UUID) -> TrainingJob | None:
    stmt = (
        select(TrainingJob)
        .where(TrainingJob.user_id == user_id)
        .order_by(desc(TrainingJob.requested_at))
    )
    return db.scalar(stmt)


def _latest_inference(db: Session, user_id: UUID) -> InferenceLog | None:
    stmt = (
        select(InferenceLog)
        .where(InferenceLog.user_id == user_id)
        .order_by(desc(InferenceLog.created_at))
    )
    return db.scalar(stmt)


def _list_user_adapters(db: Session, user_id: UUID) -> list[Adapter]:
    stmt = (
        select(Adapter)
        .where(Adapter.user_id == user_id)
        .order_by(Adapter.created_at.asc())
    )
    return list(db.scalars(stmt).all())


def _normalize_dt(value) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _refresh_window_stats(recordings: list, profile, adapter_status: dict) -> dict:
    """Summarize only the current adapter-refresh collection window."""
    started_at = _normalize_dt(
        getattr(profile, "last_adapter_refresh_completed_at", None)
    )
    window_recordings = []
    for recording in recordings:
        created_at = _normalize_dt(getattr(recording, "created_at", None))
        if started_at is None or (created_at is not None and created_at >= started_at):
            window_recordings.append(recording)

    rejected_recordings = sum(
        1 for recording in window_recordings if recording.review_status == "rejected"
    )
    return {
        "label": "Current refresh window",
        "started_at": started_at.isoformat() if started_at is not None else None,
        "accepted_recordings": int(
            adapter_status.get("accepted_since_last_adapter_refresh") or 0
        ),
        "rejected_recordings": rejected_recordings,
        "attempted_recordings": len(window_recordings),
    }


def _training_activity(adapter_status: dict, training_job: TrainingJob | None) -> dict:
    """Return plain-language worker/job state for the dashboard."""
    open_job_status = adapter_status.get("open_job_status")
    if open_job_status in {"pending", "queued", "retrying"}:
        return {
            "status": "queued",
            "label": "Worker waiting",
            "detail": (
                "A training job is queued. If this does not change, make sure the "
                "Docker worker service is running."
            ),
            "job_status": open_job_status,
            "job_id": adapter_status.get("job_id"),
        }
    if open_job_status == "running":
        return {
            "status": "training",
            "label": "Worker running",
            "detail": "The worker is training a candidate NeMo linear adapter.",
            "job_status": open_job_status,
            "job_id": adapter_status.get("job_id"),
        }

    payload = dict(training_job.result_payload or {}) if training_job is not None else {}
    job_status = getattr(training_job, "status", None)
    if job_status == "succeeded":
        published = payload.get("published") is True
        return {
            "status": "published" if published else "collecting_data",
            "label": "Worker finished",
            "detail": (
                "The candidate adapter passed evaluation and is now active."
                if published
                else (
                    "The candidate trained but stayed inactive. The current adapter or "
                    "base model remains in use while more clean clips are collected."
                )
            ),
            "job_status": job_status,
            "job_id": str(training_job.id),
            "finished_at": (
                training_job.finished_at.isoformat() if training_job.finished_at else None
            ),
        }
    if job_status in {"failed", "dead_letter"}:
        return {
            "status": "failed",
            "label": "Worker stopped",
            "detail": training_job.error_message or "The latest training job failed.",
            "job_status": job_status,
            "job_id": str(training_job.id),
            "finished_at": (
                training_job.finished_at.isoformat() if training_job.finished_at else None
            ),
        }

    return {
        "status": adapter_status.get("status", "collecting_data"),
        "label": "Collecting data",
        "detail": "No refresh job is open. Accepted clips count toward the next adapter refresh.",
        "job_status": job_status,
        "job_id": str(training_job.id) if training_job is not None else None,
    }


def _prompt_coverage(progress: dict, adapter_status: dict) -> dict:
    target = max(
        int(adapter_status["thresholds"]["min_total_accepted_recordings"]),
        int(progress["unique_prompt_count"] or 0),
        1,
    )
    return {
        "current": int(progress["unique_prompt_count"] or 0),
        "target": target,
        "label": "Unique prompts covered",
        "note": "Prompt coverage is counted from prompts already uploaded for this user.",
    }


def _inference_proof(latest_inference: InferenceLog | None, profile) -> dict:
    if latest_inference is None:
        return {
            "transcript": "",
            "adapter_version": profile.active_adapter_version,
            "personalization_applied": False,
            "acoustic_personalization_used": False,
            "fallback_used": profile.active_adapter_version is None,
            "latency_ms": 0,
        }
    acoustic_used = (
        latest_inference.adapter_version is not None
        and not latest_inference.fallback_used
    )
    return {
        "transcript": latest_inference.transcript,
        "adapter_version": latest_inference.adapter_version,
        "personalization_applied": acoustic_used,
        "acoustic_personalization_used": acoustic_used,
        "fallback_used": latest_inference.fallback_used,
        "latency_ms": latest_inference.latency_ms,
    }


def _artifact_summary(job: TrainingJob | None) -> dict:
    payload = dict(job.result_payload or {}) if job is not None else {}
    return {
        "adapter_kind": payload.get("adapter_kind", "nemo_linear_adapter"),
        "adapter_uri": payload.get("adapter_uri"),
        "adapter_config_uri": payload.get("adapter_config_uri"),
        "adapter_weights_uri": payload.get("adapter_weights_uri"),
        "evaluation_report_uri": payload.get("evaluation_report_uri"),
        "acoustic_training_report_uri": payload.get("acoustic_training_report_uri"),
    }


def _system_summary(settings) -> dict:
    return {
        "baseModel": settings.base_model_name,
        "modelRuntime": "NeMo and Torch",
        "storage": "PostgreSQL metadata plus local audio/artifact files",
        "queue": "Redis-backed adapter jobs",
        "uploadPath": "Enrollment recordings normalize to WAV before review",
        "currentPath": (
            "A NeMo linear adapter is used only when active weights load; "
            "otherwise inference uses base ASR."
        ),
    }


def _performance_summary(recordings: list, adapters: list[Adapter], adapter_status: dict) -> dict:
    accepted_rejected = _accepted_rejected_by_day(recordings)
    if not accepted_rejected:
        accepted_rejected = [{"label": "Now", "accepted": 0, "rejected": 0}]

    readiness = []
    total_seconds = 0.0
    accepted_count = 0
    for recording in recordings:
        if recording.accepted_for_training:
            accepted_count += 1
            total_seconds += float(recording.duration_seconds or 0.0)
            readiness.append({"label": f"{accepted_count} clips", "value": round(total_seconds, 1)})
    if not readiness:
        readiness = [{"label": "Start", "value": 0}]

    quality_trend = [{"label": "Base", "value": 0}]
    for index, adapter in enumerate(adapters[-4:], start=1):
        if adapter.test_wer is not None:
            quality_trend.append(
                {"label": f"Adapter {index}", "value": round(float(adapter.test_wer) * 100, 1)}
            )
    if len(quality_trend) == 1 and adapter_status.get("active_adapter_version"):
        quality_trend.append({"label": "Active", "value": 0})

    return {
        "qualityTrend": quality_trend,
        "acceptedRejected": accepted_rejected[-5:],
        "readinessAccumulation": readiness[-5:],
    }


def _accepted_rejected_by_day(recordings: list) -> list[dict]:
    grouped = defaultdict(lambda: {"accepted": 0, "rejected": 0})
    for recording in recordings:
        label = recording.created_at.strftime("%b %-d") if recording.created_at else "Today"
        if recording.accepted_for_training:
            grouped[label]["accepted"] += 1
        elif recording.review_status == "rejected":
            grouped[label]["rejected"] += 1
    return [
        {"label": label, "accepted": values["accepted"], "rejected": values["rejected"]}
        for label, values in grouped.items()
    ]


def _pipeline(recording, adapter_status: dict, training_job) -> list[dict]:
    accepted = bool(recording and recording.accepted_for_training)
    rejected = bool(recording and not recording.accepted_for_training)
    job_status = getattr(training_job, "status", None)
    result_payload = getattr(training_job, "result_payload", {}) or {}
    job_succeeded = job_status == "succeeded"
    job_failed = job_status in {"failed", "dead_letter"}
    publish_passed = (
        adapter_status.get("status") == "published"
        or result_payload.get("published") is True
    )
    evaluated = job_succeeded and "published" in result_payload
    has_snapshot = bool(
        adapter_status.get("published_adapter_version")
        or getattr(training_job, "dataset_snapshot_version", None)
    )
    open_job_status = adapter_status.get("open_job_status")
    queued = open_job_status in {"pending", "queued", "retrying"}
    running = open_job_status == "running"

    return [
        {
            "id": "recorded",
            "label": "Recorded",
            "status": "complete" if recording else "waiting",
            "detail": "The clip is paired with the prompt and session.",
            "meta": _short_time(recording.created_at) if recording else "Waiting for a take",
        },
        {
            "id": "normalized",
            "label": "Audio normalized",
            "status": "complete" if recording else "waiting",
            "detail": "The backend stores raw audio, then writes a standard WAV for model work.",
            "meta": f"{recording.sample_rate:,} Hz" if recording else "Not started",
        },
        {
            "id": "reviewed",
            "label": "Quality reviewed",
            "status": "complete" if recording else "waiting",
            "detail": "Duration, quality, clipping, speech activity, and prompt match are checked.",
            "meta": (
                f"Quality {round((recording.quality_score or 0) * 100)}%"
                if recording
                else "Not started"
            ),
        },
        {
            "id": "accepted" if accepted else "rejected",
            "label": "Accepted into dataset" if accepted else "Rejected for training",
            "status": "complete" if accepted else "blocked" if rejected else "waiting",
            "detail": (
                "This clip counts toward the next adapter refresh."
                if accepted
                else "The clip is stored for debugging, but it does not update refresh counters."
                if rejected
                else "A clip has to pass review before it can teach the voice profile."
            ),
            "meta": (
                recording.split
                if accepted
                else getattr(recording, "rejection_reason", None) or "Waiting"
            ),
        },
        {
            "id": "snapshot",
            "label": "Included in snapshot",
            "status": (
                "complete" if accepted and has_snapshot else "active" if accepted else "waiting"
            ),
            "detail": "Accepted recordings are written into train, validation, and test manifests.",
            "meta": (
                getattr(training_job, "dataset_snapshot_version", None)
                or "Next manifest build"
            ),
        },
        {
            "id": "queued",
            "label": "Training queued",
            "status": (
                "active" if queued else "complete" if running or job_succeeded else "waiting"
            ),
            "detail": (
                "The queue starts only after enough clean new clips and audio seconds "
                "accumulate."
            ),
            "meta": adapter_status.get("job_id") or "No open job",
        },
        {
            "id": "running",
            "label": "Training running",
            "status": (
                "active"
                if running
                else "complete"
                if job_succeeded
                else "blocked"
                if job_failed
                else "waiting"
            ),
            "detail": "A worker trains a candidate NeMo linear adapter from the latest manifests.",
            "meta": (getattr(training_job, "result_payload", {}) or {}).get(
                "acoustic_training_status",
                "Not running",
            ),
        },
        {
            "id": "evaluation",
            "label": "Evaluation complete",
            "status": "complete" if evaluated else "blocked" if job_failed else "waiting",
            "detail": "The backend evaluates the candidate before publishing it.",
            "meta": (
                "Publish gate passed"
                if publish_passed
                else "Candidate stayed inactive; current adapter or base model remains in use"
                if evaluated
                else "Waiting for training"
            ),
        },
        {
            "id": "published",
            "label": "Published to voice profile",
            "status": "complete" if publish_passed else "blocked" if evaluated else "waiting",
            "detail": (
                "Only a candidate that meets the publish criteria replaces the current "
                "adapter or base-model path."
            ),
            "meta": (
                adapter_status.get("published_adapter_version")
                if publish_passed
                else adapter_status.get("active_adapter_version")
                or "Base model remains active"
            ),
        },
    ]


def _short_time(value) -> str:
    return value.strftime("%-I:%M %p") if value else "Just now"
