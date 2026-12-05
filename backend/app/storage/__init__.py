from app.core.config import Settings
from app.storage.base import ImageStorage, ImageStorageError
from app.storage.local import LocalImageStorage
from app.storage.s3 import S3ImageStorage


def get_image_storage(settings: Settings) -> ImageStorage:
    if settings.storage_backend == "local":
        return LocalImageStorage(base_dir=settings.resolved_local_storage_path)
    if settings.storage_backend == "s3":
        return S3ImageStorage(
            bucket=settings.s3_bucket or "",
            region=settings.effective_s3_region,
            endpoint_url=settings.effective_s3_endpoint_url,
            access_key_id=settings.effective_s3_access_key_id,
            secret_access_key=settings.effective_s3_secret_access_key,
            key_prefix=settings.s3_key_prefix,
        )
    raise ValueError(f"Unsupported storage backend: {settings.storage_backend}")


__all__ = ["ImageStorage", "ImageStorageError", "LocalImageStorage", "S3ImageStorage", "get_image_storage"]
