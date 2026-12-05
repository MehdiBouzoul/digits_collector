from abc import ABC, abstractmethod
from uuid import UUID


class ImageStorageError(Exception):
    """Raised when reading, writing, or deleting a sample image fails."""


class ImageStorage(ABC):
    """Abstraction over binary PNG sample storage."""

    @abstractmethod
    def save_png(self, sample_id: UUID, data: bytes) -> str:
        """Persist raw PNG bytes under a unique UUID key and return the storage key."""

    @abstractmethod
    def delete(self, image_path: str) -> None:
        """Remove a stored image by its storage key (used for transaction rollback cleanup)."""

    @abstractmethod
    def exists(self, image_path: str) -> bool:
        """Check whether an image exists for the given storage key."""

    @abstractmethod
    def read_bytes(self, image_path: str) -> bytes:
        """Read raw image bytes for the given storage key."""
