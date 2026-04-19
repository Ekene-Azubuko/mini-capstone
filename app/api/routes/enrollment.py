"""Enrollment routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.db.session import get_db_session
from app.schemas.enrollment import (
    EnrollmentProgressRead,
    EnrollmentPromptRead,
    EnrollmentSessionBatchRead,
    EnrollmentSessionCreate,
    EnrollmentSessionRead,
    PromptPackRead,
)
from app.schemas.recording import RecordingRead
from app.services.enrollment_session_service import EnrollmentSessionService
from app.services.enrollment_service import EnrollmentService
from app.services.enrollment_prompt_service import EnrollmentPromptService
from app.services.preprocessing_service import PreprocessingService

router = APIRouter(prefix="/enrollment", tags=["enrollment"])


@router.get("/packs", response_model=list[PromptPackRead])
def list_prompt_packs() -> list[PromptPackRead]:
    service = EnrollmentPromptService()
    return [PromptPackRead.model_validate(pack) for pack in service.list_packs()]


@router.get("/prompts", response_model=list[EnrollmentPromptRead])
def list_prompts(
    pack_id: str | None = Query(default=None),
    include_templates: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[EnrollmentPromptRead]:
    service = EnrollmentPromptService()
    try:
        prompts = service.list_prompts(
            pack_id=pack_id,
            include_templates=include_templates,
            offset=offset,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return [EnrollmentPromptRead.model_validate(prompt) for prompt in prompts]


@router.get("/prompts/{prompt_id}", response_model=EnrollmentPromptRead)
def get_prompt(prompt_id: str) -> EnrollmentPromptRead:
    service = EnrollmentPromptService()
    prompt = service.get_prompt(prompt_id)
    if prompt is None:
        raise HTTPException(status_code=404, detail="Prompt not found")
    return EnrollmentPromptRead.model_validate(prompt)


@router.post("/{user_id}/sessions", response_model=EnrollmentSessionBatchRead)
def start_enrollment_session(
    user_id: UUID,
    payload: EnrollmentSessionCreate,
    db: Session = Depends(get_db_session),
) -> EnrollmentSessionBatchRead:
    service = EnrollmentSessionService(db)
    try:
        session, prompts = service.start_session(
            user_id=user_id,
            prompt_count=payload.prompt_count,
            include_templates=payload.include_templates,
            pack_id=payload.pack_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return EnrollmentSessionBatchRead(
        session=EnrollmentSessionRead.model_validate(session),
        prompts=[EnrollmentPromptRead.model_validate(prompt) for prompt in prompts],
    )


@router.post("/{user_id}/sessions/{session_id}/next", response_model=EnrollmentSessionBatchRead)
def get_next_prompt_batch(
    user_id: UUID,
    session_id: UUID,
    payload: EnrollmentSessionCreate,
    db: Session = Depends(get_db_session),
) -> EnrollmentSessionBatchRead:
    service = EnrollmentSessionService(db)
    try:
        session, prompts = service.next_batch(
            user_id=user_id,
            session_id=session_id,
            prompt_count=payload.prompt_count,
            include_templates=payload.include_templates,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return EnrollmentSessionBatchRead(
        session=EnrollmentSessionRead.model_validate(session),
        prompts=[EnrollmentPromptRead.model_validate(prompt) for prompt in prompts],
    )


@router.post("/{user_id}/sessions/{session_id}/complete", response_model=EnrollmentSessionRead)
def complete_enrollment_session(
    user_id: UUID,
    session_id: UUID,
    db: Session = Depends(get_db_session),
) -> EnrollmentSessionRead:
    service = EnrollmentSessionService(db)
    try:
        session = service.complete_session(user_id, session_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return EnrollmentSessionRead.model_validate(session)


@router.get("/{user_id}/progress", response_model=EnrollmentProgressRead)
def get_enrollment_progress(user_id: UUID, db: Session = Depends(get_db_session)) -> EnrollmentProgressRead:
    service = EnrollmentSessionService(db)
    return EnrollmentProgressRead(**service.get_progress(user_id))


@router.post("/{user_id}/recordings", response_model=RecordingRead)
async def upload_recording(
    user_id: UUID,
    session_id: UUID = Form(...),
    prompt_id: str | None = Form(None),
    prompt_type: str = Form(...),
    prompt_text: str | None = Form(None),
    device_type: str | None = Form(None),
    environment_type: str | None = Form(None),
    human_transcript: str | None = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db_session),
) -> RecordingRead:
    service = EnrollmentService(db)
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")
    content = await file.read()
    try:
        recording = service.ingest_recording(
            user_id=user_id,
            session_id=session_id,
            prompt_id=prompt_id,
            file_bytes=content,
            filename=file.filename,
            prompt_text=prompt_text,
            prompt_type=prompt_type,
            device_type=device_type,
            environment_type=environment_type,
            human_transcript=human_transcript,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return RecordingRead.model_validate(recording)


@router.post("/{user_id}/manifests")
def build_manifests(user_id: UUID, db: Session = Depends(get_db_session)) -> dict[str, str]:
    service = PreprocessingService(db)
    try:
        return service.build_manifests(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
