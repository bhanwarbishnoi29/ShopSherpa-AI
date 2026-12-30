"""File storage interface. Local disk now; an S3 or GCS class with the same methods can replace it."""
import uuid
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class FileStorageProvider(Protocol):
    def save(self, folder: str, extension: str, content: bytes) -> str:
        """Store the bytes and return a key."""

    def read(self, key: str) -> bytes: ...


class LocalFileStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()

    def save(self, folder: str, extension: str, content: bytes) -> str:
        # The user's file name is never used in the path.
        key = f"{folder}/{uuid.uuid4().hex}.{extension}"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return key

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Invalid storage key")
        return path


@lru_cache
def get_storage() -> FileStorageProvider:
    return LocalFileStorage(get_settings().upload_dir)
