"""FastAPI dependencies."""

from sqlalchemy.orm import Session

from app.db.session import get_db_session


DbSessionDep = Session
