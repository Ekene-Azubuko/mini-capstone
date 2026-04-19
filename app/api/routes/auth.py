"""Signup and login routes for the dashboard."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.core.config import get_settings
from app.db.session import get_db_session
from app.models.enums import EnrollmentStatus
from app.repositories.user_repository import UserRepository
from app.repositories.voice_profile_repository import VoiceProfileRepository
from app.schemas.user import AuthSessionRead, LoginCreate, SignupCreate, UserRead, VoiceProfileRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/signup", response_model=AuthSessionRead)
def signup(payload: SignupCreate, db: Session = Depends(get_db_session)) -> AuthSessionRead:
    users = UserRepository(db)
    if users.get_by_email(payload.email):
        raise HTTPException(status_code=409, detail="User already exists")

    user = users.create(
        email=payload.email,
        language_code=payload.language_code,
        consent_personalization=payload.consent_personalization,
        consent_research=payload.consent_research,
        password_hash=hash_password(payload.password),
    )
    profile = VoiceProfileRepository(db).create(
        user_id=user.id,
        base_model_version=get_settings().base_model_name,
        enrollment_status=EnrollmentStatus.PENDING.value,
    )
    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return AuthSessionRead(
        user=UserRead.model_validate(user),
        voice_profile=VoiceProfileRead.model_validate(profile),
    )


@router.post("/login", response_model=AuthSessionRead)
def login(payload: LoginCreate, db: Session = Depends(get_db_session)) -> AuthSessionRead:
    users = UserRepository(db)
    user = users.get_by_email(payload.email)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    profile = VoiceProfileRepository(db).get_by_user_id(user.id)
    if profile is None:
        profile = VoiceProfileRepository(db).create(
            user_id=user.id,
            base_model_version=get_settings().base_model_name,
            enrollment_status=EnrollmentStatus.PENDING.value,
        )
        db.commit()
        db.refresh(profile)

    return AuthSessionRead(
        user=UserRead.model_validate(user),
        voice_profile=VoiceProfileRead.model_validate(profile),
    )
