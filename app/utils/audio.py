"""Audio helpers for normalization, duration, and simple quality checks."""

from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf


@dataclass(slots=True)
class AudioQualityResult:
    duration_seconds: float
    sample_rate: int
    rms: float
    clipping_ratio: float
    quality_score: float
    peak_abs: float
    speech_ratio: float
    speech_seconds: float
    leading_silence_seconds: float
    trailing_silence_seconds: float


class AudioProcessingError(RuntimeError):
    """Raised when audio cannot be processed."""


def normalize_and_resample_audio(input_path: Path, output_path: Path, target_sample_rate: int) -> None:
    """Load audio, convert to mono float waveform, and save at target sample rate."""
    try:
        audio, _ = librosa.load(input_path, sr=target_sample_rate, mono=True)
    except Exception as exc:  # pragma: no cover
        raise AudioProcessingError(f"Failed to load audio: {input_path}") from exc
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(output_path, audio, target_sample_rate)


def inspect_audio_quality(input_path: Path) -> AudioQualityResult:
    """Compute lightweight audio quality metrics for gating and debugging."""
    audio, sample_rate = sf.read(input_path)
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)
    duration_seconds = len(audio) / float(sample_rate)
    rms = float(np.sqrt(np.mean(np.square(audio)))) if len(audio) else 0.0
    peak_abs = float(np.max(np.abs(audio))) if len(audio) else 0.0
    clipping_ratio = float(np.mean(np.abs(audio) >= 0.999)) if len(audio) else 1.0
    quality_score = max(0.0, min(1.0, rms * 5.0)) * (1.0 - min(clipping_ratio, 1.0))
    speech_ratio, speech_seconds, leading_silence_seconds, trailing_silence_seconds = (
        inspect_speech_activity(audio, sample_rate)
    )
    return AudioQualityResult(
        duration_seconds=duration_seconds,
        sample_rate=sample_rate,
        rms=rms,
        clipping_ratio=clipping_ratio,
        quality_score=quality_score,
        peak_abs=peak_abs,
        speech_ratio=speech_ratio,
        speech_seconds=speech_seconds,
        leading_silence_seconds=leading_silence_seconds,
        trailing_silence_seconds=trailing_silence_seconds,
    )


def inspect_speech_activity(
    audio: np.ndarray,
    sample_rate: int,
    *,
    frame_ms: float = 30.0,
    min_energy_threshold: float = 0.008,
) -> tuple[float, float, float, float]:
    """Estimate speech coverage using frame-level energy.

    This is a pragmatic VAD-like heuristic used to reject obviously bad enrollment clips
    without bringing in a full external VAD dependency yet.
    """
    if len(audio) == 0 or sample_rate <= 0:
        return 0.0, 0.0, 0.0, 0.0

    frame_length = max(1, int(sample_rate * (frame_ms / 1000.0)))
    frame_count = int(np.ceil(len(audio) / frame_length))
    padded_length = frame_count * frame_length
    if padded_length > len(audio):
        audio = np.pad(audio, (0, padded_length - len(audio)))
    frames = audio.reshape(frame_count, frame_length)
    frame_rms = np.sqrt(np.mean(np.square(frames), axis=1))
    noise_floor = float(np.quantile(frame_rms, 0.2)) if len(frame_rms) else 0.0
    speech_threshold = max(min_energy_threshold, noise_floor * 3.0)
    speech_mask = frame_rms >= speech_threshold
    speech_mask = _smooth_speech_mask(speech_mask)

    frame_seconds = frame_length / float(sample_rate)
    speech_frames = int(np.sum(speech_mask))
    speech_ratio = speech_frames / float(len(speech_mask)) if len(speech_mask) else 0.0
    speech_seconds = speech_frames * frame_seconds

    if not speech_frames:
        duration_seconds = len(audio) / float(sample_rate)
        return 0.0, 0.0, duration_seconds, duration_seconds

    first_speech = int(np.argmax(speech_mask))
    last_speech = len(speech_mask) - int(np.argmax(speech_mask[::-1])) - 1
    leading_silence_seconds = first_speech * frame_seconds
    trailing_silence_seconds = max(0.0, (len(speech_mask) - last_speech - 1) * frame_seconds)
    return speech_ratio, speech_seconds, leading_silence_seconds, trailing_silence_seconds


def _smooth_speech_mask(mask: np.ndarray) -> np.ndarray:
    """Remove isolated frame spikes and bridge tiny one-frame gaps."""
    if len(mask) < 3:
        return mask
    smoothed = mask.copy()
    for index in range(1, len(mask) - 1):
        if mask[index] and not mask[index - 1] and not mask[index + 1]:
            smoothed[index] = False
        elif not mask[index] and mask[index - 1] and mask[index + 1]:
            smoothed[index] = True
    return smoothed
