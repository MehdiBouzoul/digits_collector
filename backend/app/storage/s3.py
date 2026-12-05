from uuid import UUID

from app.storage.base import ImageStorage, ImageStorageError


class S3ImageStorage(ImageStorage):
    """S3-compatible object storage backend for raw PNG samples (supports Neon Object Storage & AWS S3)."""

    def __init__(
        self,
        bucket: str,
        region: str | None = None,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        key_prefix: str = "samples/",
    ) -> None:
        if not bucket:
            raise ValueError("S3_BUCKET must be configured when STORAGE_BACKEND=s3")

        try:
            import boto3  # type: ignore[import-not-found]
            from botocore.config import Config  # type: ignore[import-not-found]
            from botocore.exceptions import ClientError  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is required when STORAGE_BACKEND=s3. Install boto3 to enable S3 storage."
            ) from exc

        self._client_error_cls = ClientError
        self.bucket = bucket
        self.key_prefix = key_prefix.rstrip("/") + "/" if key_prefix else ""
        self.client = boto3.client(
            "s3",
            region_name=region or None,
            endpoint_url=endpoint_url or None,
            aws_access_key_id=access_key_id or None,
            aws_secret_access_key=secret_access_key or None,
            # Neon Object Storage requires path-style addressing and SigV4.
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4"),
        )

    def _object_key(self, sample_id: UUID) -> str:
        return f"{self.key_prefix}{sample_id}.png"

    def save_png(self, sample_id: UUID, data: bytes) -> str:
        object_key = self._object_key(sample_id)
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=object_key,
                Body=data,
                ContentType="image/png",
                IfNoneMatch="*",
            )
        except self._client_error_cls as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            # Fallback if an S3-compatible provider rejects conditional IfNoneMatch headers.
            if code in ("NotImplemented", "InvalidArgument"):
                if self.exists(object_key):
                    raise ImageStorageError(f"Sample already exists at {object_key}") from exc
                try:
                    self.client.put_object(
                        Bucket=self.bucket,
                        Key=object_key,
                        Body=data,
                        ContentType="image/png",
                    )
                except Exception as retry_exc:
                    raise ImageStorageError(f"Failed to upload PNG to S3: {retry_exc}") from retry_exc
            else:
                raise ImageStorageError(f"Failed to upload PNG to S3: {exc}") from exc
        except Exception as exc:
            raise ImageStorageError(f"Failed to upload PNG to S3: {exc}") from exc
        return object_key

    def delete(self, image_path: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=image_path)
        except Exception as exc:
            raise ImageStorageError(f"Failed to delete PNG from S3: {exc}") from exc

    def exists(self, image_path: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=image_path)
            return True
        except Exception:
            return False

    def read_bytes(self, image_path: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=image_path)
            return response["Body"].read()
        except Exception as exc:
            raise ImageStorageError(f"Failed to read PNG from S3: {exc}") from exc
