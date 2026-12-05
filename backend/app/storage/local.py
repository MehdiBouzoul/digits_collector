from pathlib import Path
from uuid import UUID

from app.storage.base import ImageStorage, ImageStorageError


class LocalImageStorage(ImageStorage):
    """Stores raw PNG files directly on the local filesystem without modification."""

    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _key_to_path(self, image_path: str) -> Path:
        filename = Path(image_path).name
        if not filename or filename != image_path.removeprefix("samples/"):
            raise ImageStorageError(f"Invalid storage key: {image_path}")
        resolved = (self.base_dir / filename).resolve()
        if resolved.parent != self.base_dir.resolve():
            raise ImageStorageError(f"Unsafe storage key path: {image_path}")
        return resolved

    def save_png(self, sample_id: UUID, data: bytes) -> str:
        storage_key = f"samples/{sample_id}.png"
        target_path = self._key_to_path(storage_key)

        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
            # Exclusive write ('xb') guarantees an existing sample can never be overwritten.
            with open(target_path, "xb") as file_obj:
                file_obj.write(data)
                file_obj.flush()
        except FileExistsError as exc:
            raise ImageStorageError(f"Sample already exists at {storage_key}") from exc
        except OSError as exc:
            raise ImageStorageError(f"Failed to write PNG sample: {exc}") from exc

        return storage_key

    def delete(self, image_path: str) -> None:
        target_path = self._key_to_path(image_path)
        try:
            target_path.unlink(missing_ok=True)
        except OSError as exc:
            raise ImageStorageError(f"Failed to delete PNG sample: {exc}") from exc

    def exists(self, image_path: str) -> bool:
        return self._key_to_path(image_path).is_file()

    def read_bytes(self, image_path: str) -> bytes:
        target_path = self._key_to_path(image_path)
        try:
            return target_path.read_bytes()
        except OSError as exc:
            raise ImageStorageError(f"Failed to read PNG sample: {exc}") from exc
