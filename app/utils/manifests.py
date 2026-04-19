"""Manifest generation utilities."""

import json
from pathlib import Path

from app.models.recording import Recording


def recordings_to_manifest_lines(recordings: list[Recording]) -> str:
    """Convert recordings to NeMo-style JSONL content."""
    lines: list[str] = []
    for recording in recordings:
        payload = {
            "audio_filepath": recording.audio_uri,
            "duration": recording.duration_seconds,
            "text": recording.normalized_transcript or recording.human_transcript or "",
            "speaker": str(recording.user_id),
            "device": recording.device_type,
            "env": recording.environment_type,
            "split": recording.split,
        }
        lines.append(json.dumps(payload))
    return "\n".join(lines) + ("\n" if lines else "")


def write_manifest(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
