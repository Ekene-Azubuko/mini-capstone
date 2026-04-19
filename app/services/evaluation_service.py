"""Evaluation metrics and reporting."""

import json
from pathlib import Path

try:
    from jiwer import cer as jiwer_cer
    from jiwer import wer as jiwer_wer
except Exception:  # pragma: no cover
    jiwer_cer = None
    jiwer_wer = None

from app.schemas.evaluation import EvaluationComparison, EvaluationMetrics
from app.utils.text import extract_proper_nouns


class EvaluationService:
    """Computes ASR evaluation metrics and writes reports."""

    @staticmethod
    def compute_wer(reference: str, hypothesis: str) -> float:
        if jiwer_wer is None:
            return _edit_error_rate(reference.split(), hypothesis.split())
        return float(jiwer_wer(reference, hypothesis))

    @staticmethod
    def compute_cer(reference: str, hypothesis: str) -> float:
        if jiwer_cer is None:
            return _edit_error_rate(list(reference), list(hypothesis))
        return float(jiwer_cer(reference, hypothesis))

    @staticmethod
    def compute_proper_noun_accuracy(reference: str, hypothesis: str) -> float:
        proper_nouns = extract_proper_nouns(reference)
        if not proper_nouns:
            return 1.0
        hypothesis_tokens = set(hypothesis.split())
        hits = sum(1 for token in proper_nouns if token in hypothesis_tokens)
        return hits / len(proper_nouns)

    def compare(self, reference: str, base_hypothesis: str, personalized_hypothesis: str) -> EvaluationComparison:
        base = EvaluationMetrics(
            wer=self.compute_wer(reference, base_hypothesis),
            cer=self.compute_cer(reference, base_hypothesis),
            proper_noun_accuracy=self.compute_proper_noun_accuracy(reference, base_hypothesis),
        )
        personalized = EvaluationMetrics(
            wer=self.compute_wer(reference, personalized_hypothesis),
            cer=self.compute_cer(reference, personalized_hypothesis),
            proper_noun_accuracy=self.compute_proper_noun_accuracy(reference, personalized_hypothesis),
        )
        return EvaluationComparison(
            base=base,
            personalized=personalized,
            improved=personalized.wer < base.wer,
        )

    def write_report(self, path: Path, payload: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _edit_error_rate(reference: list[str], hypothesis: list[str]) -> float:
    if not reference:
        return 0.0 if not hypothesis else 1.0

    previous = list(range(len(hypothesis) + 1))
    for row_index, ref_item in enumerate(reference, start=1):
        current = [row_index]
        for column_index, hyp_item in enumerate(hypothesis, start=1):
            substitution_cost = 0 if ref_item == hyp_item else 1
            current.append(
                min(
                    previous[column_index] + 1,
                    current[column_index - 1] + 1,
                    previous[column_index - 1] + substitution_cost,
                )
            )
        previous = current
    return previous[-1] / len(reference)
