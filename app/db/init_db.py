"""Helpers for local development database initialization."""

from app.db.base import Base
from app.db.session import engine
from app.models import (  # noqa: F401
    adapter,
    correction,
    dataset_snapshot,
    enrollment_session,
    inference_log,
    recording,
    training_job,
    user,
    voice_profile,
)


def create_all() -> None:
    """Create all database tables."""
    Base.metadata.create_all(bind=engine)


def main() -> None:
    """CLI entry point used by Docker startup to bootstrap fresh databases."""
    create_all()


if __name__ == "__main__":
    main()
