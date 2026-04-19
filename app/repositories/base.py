"""Common repository helpers."""

from sqlalchemy.orm import Session


class BaseRepository:
    """Base repository wrapping a SQLAlchemy session."""

    def __init__(self, db: Session) -> None:
        self.db = db
