"""Recording quality control and prompt-match scoring."""

from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from app.core.config import get_settings
from app.models.enums import RecordingReviewStatus
from app.services.asr_service import BaseASRService
from app.utils.audio import AudioQualityResult
from app.utils.text import normalize_transcript

try:
    from jiwer import wer as jiwer_wer
except Exception:  # pragma: no cover
    jiwer_wer = None


@dataclass(slots=True)
class RecordingReviewResult:
    review_status: str
    accepted_for_training: bool
    prompt_match_score: float | None
    expected_token_coverage: float | None
    qa_transcript: str | None
    rejection_reason: str | None
    warning_reasons: list[str]


class RecordingReviewService:
    """Evaluate whether an enrollment recording is usable for training."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.base_asr = BaseASRService()

    def _compute_prompt_match_score(self, expected_text: str, hypothesis_text: str) -> float | None:
        normalized_expected = normalize_transcript(expected_text)
        normalized_hypothesis = normalize_transcript(hypothesis_text)
        if not normalized_expected or not normalized_hypothesis or jiwer_wer is None:
            return None
        error_rate = float(jiwer_wer(normalized_expected, normalized_hypothesis))
        return max(0.0, 1.0 - min(1.0, error_rate))

    @staticmethod
    def _compute_expected_token_coverage(expected_text: str, hypothesis_text: str) -> float | None:
        normalized_expected = normalize_transcript(expected_text)
        normalized_hypothesis = normalize_transcript(hypothesis_text)
        expected_tokens = normalized_expected.split()
        hypothesis_tokens = normalized_hypothesis.split()
        if not expected_tokens or not hypothesis_tokens:
            return None
        matcher = SequenceMatcher(a=expected_tokens, b=hypothesis_tokens)
        matched_tokens = sum(block.size for block in matcher.get_matching_blocks())
        return matched_tokens / float(len(expected_tokens))

    def review(
        self,
        *,
        audio_path: Path,
        quality: AudioQualityResult,
        expected_text: str | None,
    ) -> RecordingReviewResult:
        rejection_reasons: list[str] = []
        warning_reasons: list[str] = []
        if quality.duration_seconds < self.settings.enrollment_min_duration_seconds:
            rejection_reasons.append("Recording too short for enrollment")
        if quality.duration_seconds > self.settings.enrollment_max_duration_seconds:
            rejection_reasons.append("Recording too long for enrollment")
        if quality.quality_score < self.settings.min_audio_quality_score:
            rejection_reasons.append("Audio quality score below threshold")
        if quality.clipping_ratio > self.settings.max_clipping_ratio:
            rejection_reasons.append("Recording appears clipped")
        if quality.speech_seconds < self.settings.min_speech_seconds:
            rejection_reasons.append("Not enough speech detected for training")
        if quality.speech_ratio < self.settings.min_speech_ratio:
            warning_reasons.append("Low speech ratio detected")
        if quality.leading_silence_seconds > self.settings.max_leading_silence_seconds:
            warning_reasons.append("Long silence before speech starts")
        if quality.trailing_silence_seconds > self.settings.max_trailing_silence_seconds:
            warning_reasons.append("Long silence after speech ends")

        qa_transcript: str | None = None
        prompt_match_score: float | None = None
        expected_token_coverage: float | None = None
        if expected_text and self.settings.enable_prompt_match_asr:
            try:
                qa_transcript = self.base_asr.transcribe_one(str(audio_path))
                prompt_match_score = self._compute_prompt_match_score(expected_text, qa_transcript)
                expected_token_coverage = self._compute_expected_token_coverage(expected_text, qa_transcript)
            except Exception:  # pragma: no cover
                qa_transcript = None
                prompt_match_score = None
                expected_token_coverage = None

        if prompt_match_score is not None and prompt_match_score < self.settings.min_prompt_match_score:
            warning_reasons.append("Prompt match score below threshold")
        if (
            expected_token_coverage is not None
            and expected_token_coverage < self.settings.min_expected_token_coverage
        ):
            warning_reasons.append("Prompt read appears incomplete or words were skipped")

        if rejection_reasons:
            return RecordingReviewResult(
                review_status=RecordingReviewStatus.REJECTED.value,
                accepted_for_training=False,
                prompt_match_score=prompt_match_score,
                expected_token_coverage=expected_token_coverage,
                qa_transcript=qa_transcript,
                rejection_reason="; ".join(rejection_reasons),
                warning_reasons=warning_reasons,
            )

        return RecordingReviewResult(
            review_status=RecordingReviewStatus.ACCEPTED.value,
            accepted_for_training=True,
            prompt_match_score=prompt_match_score,
            expected_token_coverage=expected_token_coverage,
            qa_transcript=qa_transcript,
            rejection_reason=None,
            warning_reasons=warning_reasons,
        )
