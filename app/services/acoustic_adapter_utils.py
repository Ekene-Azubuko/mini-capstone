"""Shared helpers for NeMo acoustic adapter artifacts."""

from __future__ import annotations

import re


def build_nemo_adapter_name(adapter_version: str, module_name: str = "encoder") -> str:
    """Build a NeMo adapter name from an adapter version string."""
    suffix = re.sub(r"[^0-9A-Za-z_]+", "_", adapter_version).strip("_")
    if not suffix:
        suffix = "user_adapter"
    return f"{module_name}:{suffix}"
