"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = Field(default="YOICE", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/adaptive_asr",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    cors_origins: str = Field(
        default=(
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:8080,http://127.0.0.1:8080"
        ),
        alias="CORS_ORIGINS",
    )

    storage_root: Path = Field(default=Path("./var/storage"), alias="STORAGE_ROOT")
    model_cache_dir: Path = Field(default=Path("./var/models"), alias="MODEL_CACHE_DIR")

    base_model_name: str = Field(default="stt_en_conformer_ctc_small", alias="BASE_MODEL_NAME")
    base_model_device: str = Field(default="cpu", alias="BASE_MODEL_DEVICE")
    default_sample_rate: int = Field(default=16000, alias="DEFAULT_SAMPLE_RATE")
    max_upload_mb: int = Field(default=50, alias="MAX_UPLOAD_MB")
    enable_personalization: bool = Field(default=True, alias="ENABLE_PERSONALIZATION")
    acoustic_personalization_enabled: bool = Field(
        default=True, alias="ACOUSTIC_PERSONALIZATION_ENABLED"
    )
    acoustic_training_backend: str = Field(
        default="nemo_ctc_finetune", alias="ACOUSTIC_TRAINING_BACKEND"
    )
    acoustic_training_strategy: str = Field(
        default="nemo_linear_adapter", alias="ACOUSTIC_TRAINING_STRATEGY"
    )
    min_accepted_recordings_for_acoustic_training: int = Field(
        default=40, alias="MIN_ACCEPTED_RECORDINGS_FOR_ACOUSTIC_TRAINING"
    )
    min_accepted_audio_seconds_for_acoustic_training: int = Field(
        default=300, alias="MIN_ACCEPTED_AUDIO_SECONDS_FOR_ACOUSTIC_TRAINING"
    )
    auto_enqueue_adapter_training: bool = Field(
        default=True, alias="AUTO_ENQUEUE_ADAPTER_TRAINING"
    )
    min_new_accepted_recordings_for_adapter_refresh: int = Field(
        default=10, alias="MIN_NEW_ACCEPTED_RECORDINGS_FOR_ADAPTER_REFRESH"
    )
    min_new_accepted_audio_seconds_for_adapter_refresh: int = Field(
        default=60, alias="MIN_NEW_ACCEPTED_AUDIO_SECONDS_FOR_ADAPTER_REFRESH"
    )
    acoustic_max_epochs: int = Field(default=3, alias="ACOUSTIC_MAX_EPOCHS")
    acoustic_batch_size: int = Field(default=4, alias="ACOUSTIC_BATCH_SIZE")
    acoustic_learning_rate: float = Field(default=1e-4, alias="ACOUSTIC_LEARNING_RATE")
    acoustic_freeze_encoder: bool = Field(default=False, alias="ACOUSTIC_FREEZE_ENCODER")
    acoustic_execute_training: bool = Field(default=True, alias="ACOUSTIC_EXECUTE_TRAINING")
    acoustic_num_workers: int = Field(default=0, alias="ACOUSTIC_NUM_WORKERS")
    acoustic_pin_memory: bool = Field(default=False, alias="ACOUSTIC_PIN_MEMORY")
    acoustic_trim_silence: bool = Field(default=False, alias="ACOUSTIC_TRIM_SILENCE")
    acoustic_adapter_module_name: str = Field(
        default="encoder", alias="ACOUSTIC_ADAPTER_MODULE_NAME"
    )
    acoustic_adapter_dim: int = Field(default=32, alias="ACOUSTIC_ADAPTER_DIM")
    acoustic_adapter_dropout: float = Field(default=0.0, alias="ACOUSTIC_ADAPTER_DROPOUT")
    acoustic_adapter_filename: str = Field(
        default="adapter_weights.pt", alias="ACOUSTIC_ADAPTER_FILENAME"
    )
    min_corrections_for_retrain: int = Field(default=20, alias="MIN_CORRECTIONS_FOR_RETRAIN")
    min_corrected_audio_seconds_for_retrain: int = Field(
        default=300, alias="MIN_CORRECTED_AUDIO_SECONDS_FOR_RETRAIN"
    )
    enrollment_min_duration_seconds: float = Field(
        default=1.5, alias="ENROLLMENT_MIN_DURATION_SECONDS"
    )
    enrollment_max_duration_seconds: float = Field(
        default=15.0, alias="ENROLLMENT_MAX_DURATION_SECONDS"
    )
    min_audio_quality_score: float = Field(default=0.08, alias="MIN_AUDIO_QUALITY_SCORE")
    max_clipping_ratio: float = Field(default=0.02, alias="MAX_CLIPPING_RATIO")
    min_speech_ratio: float = Field(default=0.2, alias="MIN_SPEECH_RATIO")
    min_speech_seconds: float = Field(default=1.0, alias="MIN_SPEECH_SECONDS")
    max_leading_silence_seconds: float = Field(
        default=1.5, alias="MAX_LEADING_SILENCE_SECONDS"
    )
    max_trailing_silence_seconds: float = Field(
        default=1.5, alias="MAX_TRAILING_SILENCE_SECONDS"
    )
    min_prompt_match_score: float = Field(default=0.55, alias="MIN_PROMPT_MATCH_SCORE")
    min_expected_token_coverage: float = Field(
        default=0.7, alias="MIN_EXPECTED_TOKEN_COVERAGE"
    )
    enable_prompt_match_asr: bool = Field(default=True, alias="ENABLE_PROMPT_MATCH_ASR")
    prompt_snap_threshold: float = Field(default=0.72, alias="PROMPT_SNAP_THRESHOLD")
    training_queue_name: str = Field(default="adapter_training_jobs", alias="TRAINING_QUEUE_NAME")
    training_queue_block_seconds: int = Field(default=5, alias="TRAINING_QUEUE_BLOCK_SECONDS")
    training_job_max_attempts: int = Field(default=3, alias="TRAINING_JOB_MAX_ATTEMPTS")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    settings = Settings()
    settings.storage_root.mkdir(parents=True, exist_ok=True)
    settings.model_cache_dir.mkdir(parents=True, exist_ok=True)
    return settings
