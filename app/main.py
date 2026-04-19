"""FastAPI application bootstrap."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import adapters, auth, corrections, dashboard, enrollment, health, inference, users
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.init_db import create_all

configure_logging()
settings = get_settings()
app = FastAPI(title=settings.app_name)
UI_DIR = Path(__file__).resolve().parents[1] / "ui" / "voice-profile-console"
cors_origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(dashboard.router)
app.include_router(enrollment.router)
app.include_router(inference.router)
app.include_router(adapters.router)
app.include_router(corrections.router)

app.mount("/console/assets", StaticFiles(directory=UI_DIR), name="console-assets")


@app.on_event("startup")
def create_database_tables() -> None:
    """Create SQLite/Postgres tables for local MVP runs when they are missing."""
    create_all()


@app.get("/console", include_in_schema=False)
def voice_profile_console() -> FileResponse:
    return FileResponse(UI_DIR / "index.html")
