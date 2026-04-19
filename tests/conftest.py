import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402

from app.core.config import get_settings  # noqa: E402


@pytest.fixture(autouse=True)
def _test_settings_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "storage"))
    monkeypatch.setenv("MODEL_CACHE_DIR", str(tmp_path / "models"))
    monkeypatch.setenv("ACOUSTIC_TRAINING_STRATEGY", "nemo_linear_adapter")
    monkeypatch.setenv("MIN_ACCEPTED_RECORDINGS_FOR_ACOUSTIC_TRAINING", "40")
    monkeypatch.setenv("MIN_ACCEPTED_AUDIO_SECONDS_FOR_ACOUSTIC_TRAINING", "300")
    monkeypatch.setenv("MIN_NEW_ACCEPTED_RECORDINGS_FOR_ADAPTER_REFRESH", "10")
    monkeypatch.setenv("MIN_NEW_ACCEPTED_AUDIO_SECONDS_FOR_ADAPTER_REFRESH", "60")
    monkeypatch.setenv("ENABLE_PROMPT_MATCH_ASR", "true")
    monkeypatch.setenv("ENROLLMENT_MIN_DURATION_SECONDS", "1.5")
    monkeypatch.setenv("ENROLLMENT_MAX_DURATION_SECONDS", "15.0")
    monkeypatch.setenv("MIN_AUDIO_QUALITY_SCORE", "0.08")
    monkeypatch.setenv("MAX_CLIPPING_RATIO", "0.02")
    monkeypatch.setenv("MIN_SPEECH_RATIO", "0.2")
    monkeypatch.setenv("MIN_SPEECH_SECONDS", "1.0")
    monkeypatch.setenv("MIN_PROMPT_MATCH_SCORE", "0.55")
    monkeypatch.setenv("MIN_EXPECTED_TOKEN_COVERAGE", "0.7")
    monkeypatch.setenv("MAX_LEADING_SILENCE_SECONDS", "1.5")
    monkeypatch.setenv("MAX_TRAILING_SILENCE_SECONDS", "1.5")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
