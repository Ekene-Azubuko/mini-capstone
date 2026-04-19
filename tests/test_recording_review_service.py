from pathlib import Path

from app.services.recording_review_service import RecordingReviewService
from app.utils.audio import AudioQualityResult


def _quality(**overrides) -> AudioQualityResult:
    payload = {
        "duration_seconds": 3.0,
        "sample_rate": 16000,
        "rms": 0.1,
        "clipping_ratio": 0.0,
        "quality_score": 0.5,
        "peak_abs": 0.3,
        "speech_ratio": 0.1,
        "speech_seconds": 2.0,
        "leading_silence_seconds": 2.0,
        "trailing_silence_seconds": 2.0,
    }
    payload.update(overrides)
    return AudioQualityResult(**payload)


def test_prompt_match_and_silence_issues_are_warnings_not_rejections() -> None:
    service = RecordingReviewService()
    service.base_asr.transcribe_one = lambda path: "turn lights"  # type: ignore[method-assign]

    result = service.review(
        audio_path=Path("fake.wav"),
        quality=_quality(),
        expected_text="Turn the hallway lights off",
    )

    assert result.accepted_for_training is True
    assert result.review_status == "accepted"
    assert result.rejection_reason is None
    assert "Prompt match score below threshold" in result.warning_reasons
    assert "Long silence before speech starts" in result.warning_reasons
    assert "Long silence after speech ends" in result.warning_reasons


def test_short_or_low_speech_clip_is_still_rejected() -> None:
    service = RecordingReviewService()

    result = service.review(
        audio_path=Path("fake.wav"),
        quality=_quality(duration_seconds=0.8, speech_seconds=0.2),
        expected_text=None,
    )

    assert result.accepted_for_training is False
    assert result.review_status == "rejected"
    assert "Recording too short for enrollment" in result.rejection_reason
    assert "Not enough speech detected for training" in result.rejection_reason
