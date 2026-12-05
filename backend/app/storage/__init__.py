import os

from app.core.config import Settings
from app.storage.base import ImageStorage, ImageStorageError
from app.storage.local import LocalImageStorage
from app.storage.s3 import S3ImageStorage


def get_image_storage(settings: Settings) -> ImageStorage:
    backend = settings.storage_backend
    if os.environ.get("VERCEL") and backend == "local":
        if settings.s3_bucket:
            backend = "s3"
        else:
            raise ValueError("Local storage cannot persist files on Vercel. Set STORAGE_BACKEND=s3 and S3_BUCKET.")

    if backend == "local":
        return LocalImageStorage(base_dir=settings.resolved_local_storage_path)
    if backend == "s3":
        return S3ImageStorage(
            bucket=settings.s3_bucket or "",
            region=settings.effective_s3_region,
            endpoint_url=settings.effective_s3_endpoint_url,
            access_key_id=settings.effective_s3_access_key_id,
            secret_access_key=settings.effective_s3_secret_access_key,
            key_prefix=settings.s3_key_prefix,
        )
    raise ValueError(f"Unsupported storage backend: {backend}")


__all__ = ["ImageStorage", "ImageStorageError", "LocalImageStorage", "S3ImageStorage", "get_image_storage"]
