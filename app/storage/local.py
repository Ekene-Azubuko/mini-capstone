"""Local filesystem storage backend."""

from pathlib import Path

from app.core.config import get_settings
from app.storage.base import StorageBackend


class LocalStorageBackend(StorageBackend):
    """Stores artifacts under STORAGE_ROOT."""

    def __init__(self) -> None:
        self.root = get_settings().storage_root
        self.root.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, relative_path: str, content: bytes) -> str:
        output = self.root / relative_path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(content)
        return str(output)

    def save_text(self, relative_path: str, content: str) -> str:
        output = self.root / relative_path
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(content, encoding="utf-8")
        return str(output)

    def open_local_path(self, uri: str) -> Path:
        return Path(uri)
