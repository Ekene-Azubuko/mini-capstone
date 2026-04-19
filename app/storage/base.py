"""Abstract storage interface."""

from abc import ABC, abstractmethod
from pathlib import Path


class StorageBackend(ABC):
    """Storage interface to support local or remote object storage."""

    @abstractmethod
    def save_bytes(self, relative_path: str, content: bytes) -> str:
        raise NotImplementedError

    @abstractmethod
    def save_text(self, relative_path: str, content: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def open_local_path(self, uri: str) -> Path:
        raise NotImplementedError
