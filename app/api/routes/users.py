"""User and voice profile routes."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.enums import EnrollmentStatus
from app.repositories.user_repository import UserRepository
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.schemas.user import UserCreate, UserRead, VoiceProfileRead

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserRead)
def create_user(payload: UserCreate, db: Session = Depends(get_db_session)) -> UserRead:
    users = UserRepository(db)
    if users.get_by_email(payload.email):
        raise HTTPException(status_code=409, detail="User already exists")
    user = users.create(**payload.model_dump())
    VoiceProfileRepository(db).create(
        user_id=user.id,
        base_model_version=get_settings().base_model_name,
        enrollment_status=EnrollmentStatus.PENDING.value,
    )
    db.commit()
    db.refresh(user)
    return UserRead.model_validate(user)


@router.get("/{user_id}/voice-profile", response_model=VoiceProfileRead)
def get_voice_profile(user_id, db: Session = Depends(get_db_session)) -> VoiceProfileRead:
    profile = VoiceProfileRepository(db).get_by_user_id(user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Voice profile not found")
    return VoiceProfileRead.model_validate(profile)
