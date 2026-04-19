"""Transcript normalization utilities."""

import re


def normalize_transcript(text: str) -> str:
    """Normalize user transcripts for training and evaluation consistency."""
    lowered = text.strip().lower()
    lowered = re.sub(r"[^a-z0-9\s']", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered.strip()


def extract_proper_nouns(reference_text: str) -> list[str]:
    """Very lightweight proper noun extraction based on title-cased tokens.

    This is intentionally simple for the MVP. In production, replace this with
    domain lexicons or a named entity recognition component.
    """
    return [token for token in reference_text.split() if token[:1].isupper()]
