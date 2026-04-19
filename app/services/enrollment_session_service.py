"""Enrollment session orchestration for continuous prompt flows."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.data.enrollment_prompts import EnrollmentPromptDefinition
from app.repositories.dataset_snapshot_repository import DatasetSnapshotRepository
from app.repositories.enrollment_session_repository import EnrollmentSessionRepository
from app.repositories.recording_repository import RecordingRepository
from app.services.enrollment_prompt_service import EnrollmentPromptService


class EnrollmentSessionService:
    """Manage continuous prompt sessions and progress reporting."""

    PACK_ROTATION = [
        "core_balanced",
        "assistant_command",
        "numbers_codes",
        "conversational",
        "names_acronyms",
    ]

    def __init__(self, db: Session) -> None:
        self.db = db
        self.sessions = EnrollmentSessionRepository(db)
        self.recordings = RecordingRepository(db)
        self.snapshots = DatasetSnapshotRepository(db)
        self.prompts = EnrollmentPromptService()

    def _choose_pack(self, user_id: UUID, requested_pack_id: str | None) -> str | None:
        if requested_pack_id is not None:
            return requested_pack_id
        completed_sessions = [
            session
            for session in self.sessions.list_for_user(user_id)
            if session.status == "completed"
        ]
        if not self.PACK_ROTATION:
            return None
        return self.PACK_ROTATION[len(completed_sessions) % len(self.PACK_ROTATION)]

    def _build_prompt_stack(
        self,
        *,
        pack_id: str | None,
        include_templates: bool,
    ) -> list[EnrollmentPromptDefinition]:
        """Return the ordered prompt stack for a pack."""
        return self.prompts.list_prompts(
            pack_id=pack_id,
            include_templates=include_templates,
            limit=10_000,
        )

    def ensure_prompt_stack(
        self,
        session,
        *,
        include_templates: bool,
    ):
        """Keep session.prompt_history usable as the active prompt queue.

        Older sessions used this field as a served-history list. This method keeps
        any existing order, removes invalid/duplicate prompt IDs, and appends any
        missing prompts from the current pack so the field can act as a stable
        rotation stack.
        """
        prompts = self._build_prompt_stack(
            pack_id=session.current_pack_id,
            include_templates=include_templates,
        )
        known_prompt_ids = [prompt.prompt_id for prompt in prompts]
        known_prompt_id_set = set(known_prompt_ids)

        stack: list[str] = []
        for prompt_id in session.prompt_history or []:
            if prompt_id in known_prompt_id_set and prompt_id not in stack:
                stack.append(prompt_id)

        stack.extend(
            prompt_id for prompt_id in known_prompt_ids if prompt_id not in stack
        )
        if stack != (session.prompt_history or []):
            session.prompt_history = stack
            self.db.add(session)
        return session

    def peek_prompt_batch(
        self,
        session,
        *,
        prompt_count: int,
        include_templates: bool,
    ) -> list[EnrollmentPromptDefinition]:
        """Return the first prompts in the stack without rotating them."""
        self.ensure_prompt_stack(session, include_templates=include_templates)
        prompts: list[EnrollmentPromptDefinition] = []
        for prompt_id in (session.prompt_history or [])[:prompt_count]:
            prompt = self.prompts.get_prompt(prompt_id)
            if prompt is not None:
                prompts.append(prompt)
        return prompts

    def rotate_prompt_to_bottom(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        prompt_id: str | None,
        include_templates: bool = False,
    ):
        """Move a recorded prompt to the bottom of the active stack."""
        if prompt_id is None:
            return None
        session = self.sessions.get(session_id)
        if session is None or session.user_id != user_id:
            raise ValueError("Enrollment session not found")

        self.ensure_prompt_stack(session, include_templates=include_templates)
        stack = list(session.prompt_history or [])
        if prompt_id in stack:
            stack.remove(prompt_id)
        elif self.prompts.get_prompt(prompt_id) is None:
            raise ValueError("Unknown enrollment prompt")
        stack.append(prompt_id)
        session.prompt_history = stack
        session.prompts_served_count += 1
        self.db.add(session)
        return session

    def start_session(
        self,
        *,
        user_id: UUID,
        prompt_count: int,
        include_templates: bool,
        pack_id: str | None,
    ):
        selected_pack_id = self._choose_pack(user_id, pack_id)
        prompts = self._build_prompt_stack(
            pack_id=selected_pack_id,
            include_templates=include_templates,
        )
        session = self.sessions.create(
            user_id=user_id,
            current_pack_id=selected_pack_id,
            prompt_history=[prompt.prompt_id for prompt in prompts],
        )
        prompt_batch = self.peek_prompt_batch(
            session,
            prompt_count=prompt_count,
            include_templates=include_templates,
        )
        session.prompts_served_count = 0
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session, prompt_batch

    def next_batch(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        prompt_count: int,
        include_templates: bool,
    ):
        session = self.sessions.get(session_id)
        if session is None or session.user_id != user_id:
            raise ValueError("Enrollment session not found")
        prompts = self.peek_prompt_batch(
            session,
            prompt_count=prompt_count,
            include_templates=include_templates,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session, prompts

    def complete_session(self, user_id: UUID, session_id: UUID):
        session = self.sessions.get(session_id)
        if session is None or session.user_id != user_id:
            raise ValueError("Enrollment session not found")
        session.status = "completed"
        recordings = self.recordings.list_for_session(session_id)
        session.accepted_recordings_count = sum(
            1 for recording in recordings if recording.accepted_for_training
        )
        session.rejected_recordings_count = sum(
            1 for recording in recordings if not recording.accepted_for_training
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def get_progress(self, user_id: UUID) -> dict:
        recordings = self.recordings.list_for_user(user_id)
        sessions = self.sessions.list_for_user(user_id)
        accepted_recordings = sum(
            1 for recording in recordings if recording.accepted_for_training
        )
        rejected_recordings = sum(
            1 for recording in recordings if recording.review_status == "rejected"
        )
        pending_recordings = sum(
            1 for recording in recordings if recording.review_status == "pending"
        )
        recording_dates = sorted(
            {
                recording.created_at.date()
                for recording in recordings
                if recording.accepted_for_training
            },
            reverse=True,
        )
        streak_days = 0
        current_day = datetime.utcnow().date()
        for record_date in recording_dates:
            if record_date == current_day - timedelta(days=streak_days):
                streak_days += 1
            elif record_date < current_day - timedelta(days=streak_days):
                break
        latest_snapshot = self.snapshots.get_latest_for_user(user_id)
        unique_prompt_count = len(
            {recording.prompt_id for recording in recordings if recording.prompt_id}
        )
        return {
            "accepted_recordings": accepted_recordings,
            "rejected_recordings": rejected_recordings,
            "pending_recordings": pending_recordings,
            "total_sessions": len(sessions),
            "active_sessions": sum(
                1 for session in sessions if session.status == "active"
            ),
            "completed_sessions": sum(
                1 for session in sessions if session.status == "completed"
            ),
            "voice_streak_days": streak_days,
            "unique_prompt_count": unique_prompt_count,
            "latest_snapshot_version": (
                latest_snapshot.snapshot_version if latest_snapshot else None
            ),
        }
