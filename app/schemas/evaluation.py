"""Evaluation schemas."""

from pydantic import BaseModel


class EvaluationMetrics(BaseModel):
    wer: float
    cer: float
    proper_noun_accuracy: float


class EvaluationComparison(BaseModel):
    base: EvaluationMetrics
    personalized: EvaluationMetrics
    improved: bool
