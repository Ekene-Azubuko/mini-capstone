from types import SimpleNamespace
from uuid import uuid4

from app.services.enrollment_session_service import EnrollmentSessionService


class _FakeDB:
    def add(self, value) -> None:
        return None

    def flush(self) -> None:
        return None

    def commit(self) -> None:
        return None

    def refresh(self, value) -> None:
        return None


class _FakeSessionRepository:
    def __init__(self) -> None:
        self.sessions = {}

    def create(self, **kwargs):
        session = SimpleNamespace(
            id=uuid4(),
            status="active",
            prompts_served_count=0,
            accepted_recordings_count=0,
            rejected_recordings_count=0,
            **kwargs,
        )
        self.sessions[session.id] = session
        return session

    def get(self, session_id):
        return self.sessions.get(session_id)

    def list_for_user(self, user_id):
        return [
            session
            for session in self.sessions.values()
            if session.user_id == user_id
        ]


def _service() -> tuple[EnrollmentSessionService, _FakeSessionRepository]:
    service = EnrollmentSessionService(_FakeDB())
    sessions = _FakeSessionRepository()
    service.sessions = sessions
    return service, sessions


def test_start_session_stores_pack_prompts_as_a_stack() -> None:
    service, _ = _service()
    user_id = uuid4()

    session, prompts = service.start_session(
        user_id=user_id,
        prompt_count=2,
        include_templates=False,
        pack_id="assistant_command",
    )

    assert [prompt.prompt_id for prompt in prompts] == ["cmd-031", "cmd-032"]
    assert session.prompt_history[:3] == ["cmd-031", "cmd-032", "cmd-033"]
    assert session.prompt_history[-1].startswith("cmd-")
    assert session.prompts_served_count == 0


def test_peek_prompt_batch_does_not_rotate_stack_on_refresh() -> None:
    service, _ = _service()
    user_id = uuid4()
    session, first_prompts = service.start_session(
        user_id=user_id,
        prompt_count=3,
        include_templates=False,
        pack_id="assistant_command",
    )

    second_prompts = service.peek_prompt_batch(
        session,
        prompt_count=3,
        include_templates=False,
    )

    assert [prompt.prompt_id for prompt in second_prompts] == [
        prompt.prompt_id for prompt in first_prompts
    ]
    assert session.prompt_history[:3] == ["cmd-031", "cmd-032", "cmd-033"]


def test_recorded_prompt_rotates_to_bottom_even_if_it_was_rejected() -> None:
    service, _ = _service()
    user_id = uuid4()
    session, _ = service.start_session(
        user_id=user_id,
        prompt_count=3,
        include_templates=False,
        pack_id="assistant_command",
    )

    service.rotate_prompt_to_bottom(
        user_id=user_id,
        session_id=session.id,
        prompt_id="cmd-031",
    )

    assert session.prompt_history[:3] == ["cmd-032", "cmd-033", "cmd-034"]
    assert session.prompt_history[-1] == "cmd-031"
    assert session.prompts_served_count == 1
