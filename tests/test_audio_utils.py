import numpy as np
import pytest

from app.utils.audio import inspect_speech_activity


def test_inspect_speech_activity_detects_speech_region() -> None:
    sample_rate = 100
    audio = np.concatenate(
        [
            np.zeros(20, dtype=float),
            np.full(60, 0.2, dtype=float),
            np.zeros(20, dtype=float),
        ]
    )

    speech_ratio, speech_seconds, leading_silence, trailing_silence = inspect_speech_activity(
        audio,
        sample_rate,
        frame_ms=100.0,
        min_energy_threshold=0.01,
    )

    assert speech_ratio == pytest.approx(0.6)
    assert speech_seconds == pytest.approx(0.6)
    assert leading_silence == pytest.approx(0.2)
    assert trailing_silence == pytest.approx(0.2)


def test_inspect_speech_activity_returns_zero_for_silence() -> None:
    sample_rate = 100
    audio = np.zeros(100, dtype=float)

    speech_ratio, speech_seconds, leading_silence, trailing_silence = inspect_speech_activity(
        audio,
        sample_rate,
        frame_ms=100.0,
        min_energy_threshold=0.01,
    )

    assert speech_ratio == 0.0
    assert speech_seconds == 0.0
    assert leading_silence == pytest.approx(1.0)
    assert trailing_silence == pytest.approx(1.0)
