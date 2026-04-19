"""Shared base ASR loading and transcription service."""

import os
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings

try:
    import torch
except Exception:  # pragma: no cover
    torch = None

try:
    from nemo.collections.asr.models import ASRModel
except Exception:  # pragma: no cover
    ASRModel = None


class BaseASRService:
    """Loads and transcribes with a shared NeMo base ASR model."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _prepare_model(self, model):
        """Move the model to the configured device and switch to eval mode."""
        device = (
            torch.device(self.settings.base_model_device)
            if torch is not None
            else self.settings.base_model_device
        )
        if hasattr(model, "to"):
            model = model.to(device)
        if hasattr(model, "eval"):
            model.eval()
        return model

    def _load_model_from_source(self, model_name: str):
        source_path = Path(model_name)
        if source_path.exists() and source_path.suffix == ".nemo":
            return ASRModel.restore_from(restore_path=str(source_path))
        return ASRModel.from_pretrained(model_name=model_name)

    @staticmethod
    def _extract_transcript(result) -> str:
        """Return only the transcript text from NeMo transcription results."""
        text = getattr(result, "text", None)
        if text is not None:
            return str(text)
        if isinstance(result, dict) and result.get("text") is not None:
            return str(result["text"])
        return str(result)

    @lru_cache(maxsize=1)  # noqa: B019
    def load_base_model(self):
        """Load the NeMo base model.

        This is a real integration point. It will run if the selected model name is
        available in the installed NeMo environment.
        """
        if ASRModel is None:
            raise RuntimeError("NeMo ASRModel could not be imported. Check environment setup.")
        model = self._load_model_from_source(self.settings.base_model_name)
        return self._prepare_model(model)

    @lru_cache(maxsize=4)  # noqa: B019
    def load_model_with_adapter(self, adapter_weights_path: str, adapter_name: str):
        """Load the configured base model with one NeMo adapter artifact attached."""
        if ASRModel is None:
            raise RuntimeError("NeMo ASRModel could not be imported. Check environment setup.")
        weights_path = Path(adapter_weights_path)
        if not weights_path.exists():
            raise FileNotFoundError(f"Adapter weights not found at {adapter_weights_path}")

        model = self._load_model_from_source(self.settings.base_model_name)
        if not hasattr(model, "replace_adapter_compatible_modules"):
            raise RuntimeError("NeMo model does not support adapter-compatible module replacement.")
        model.replace_adapter_compatible_modules(update_config=True, verbose=True)
        os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
        model.load_adapters(str(weights_path), map_location=self.settings.base_model_device)
        model.set_enabled_adapters(name=adapter_name, enabled=True)
        return self._prepare_model(model)

    def transcribe_batch(self, audio_paths: list[str]) -> list[str]:
        """Transcribe a list of audio file paths using the base model."""
        model = self.load_base_model()
        results = model.transcribe(audio=audio_paths)
        return [self._extract_transcript(item) for item in results]

    def transcribe_batch_with_adapter(
        self,
        audio_paths: list[str],
        adapter_weights_path: str,
        adapter_name: str,
    ) -> list[str]:
        """Transcribe a batch using the base NeMo model plus adapter-only weights."""
        model = self.load_model_with_adapter(adapter_weights_path, adapter_name)
        results = model.transcribe(audio=audio_paths)
        return [self._extract_transcript(item) for item in results]

    def transcribe_one(self, audio_path: str) -> str:
        """Transcribe a single audio file."""
        return self.transcribe_batch([audio_path])[0]

    def transcribe_one_with_adapter(
        self,
        audio_path: str,
        adapter_weights_path: str,
        adapter_name: str,
    ) -> str:
        """Transcribe one file using adapter-only acoustic personalization."""
        return self.transcribe_batch_with_adapter(
            [audio_path],
            adapter_weights_path,
            adapter_name,
        )[0]

    def clear_adapter_cache(self) -> None:
        """Clear cached adapter-attached model instances after a publish event."""
        self.load_model_with_adapter.cache_clear()

    def stream_transcribe_placeholder(self) -> None:
        """Placeholder to show where live streaming support will be added later."""
        raise NotImplementedError("Streaming transcription will be added in a later phase.")
