from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


def normalize_postgres_url(url: str) -> str:
    """Ensure PostgreSQL URLs use the psycopg v3 SQLAlchemy dialect."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), str(REPO_ROOT / ".env.local")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(..., alias="DATABASE_URL")
    database_url_unpooled: str | None = Field(default=None, alias="DATABASE_URL_UNPOOLED")
    api_host: str = Field(default="127.0.0.1", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")
    frontend_url: str = Field(default="http://localhost:5173", alias="FRONTEND_URL")

    storage_backend: Literal["local", "s3"] = Field(default="local", alias="STORAGE_BACKEND")
    local_storage_path: str = Field(default="../storage/samples", alias="LOCAL_STORAGE_PATH")
    max_upload_size_mb: int = Field(default=5, ge=1, le=50, alias="MAX_UPLOAD_SIZE_MB")

    s3_bucket: str | None = Field(default=None, alias="S3_BUCKET")
    s3_region: str | None = Field(default=None, alias="S3_REGION")
    s3_endpoint_url: str | None = Field(default=None, alias="S3_ENDPOINT_URL")
    s3_access_key_id: str | None = Field(default=None, alias="S3_ACCESS_KEY_ID")
    s3_secret_access_key: str | None = Field(default=None, alias="S3_SECRET_ACCESS_KEY")
    s3_key_prefix: str = Field(default="samples/", alias="S3_KEY_PREFIX")

    # Standard AWS_* aliases (e.g. injected by Neon Object Storage / Vercel env vars)
    aws_region: str | None = Field(default=None, alias="AWS_REGION")
    aws_endpoint_url_s3: str | None = Field(default=None, alias="AWS_ENDPOINT_URL_S3")
    aws_access_key_id: str | None = Field(default=None, alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str | None = Field(default=None, alias="AWS_SECRET_ACCESS_KEY")

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("DATABASE_URL must be configured")
        return normalize_postgres_url(value.strip())

    @field_validator("database_url_unpooled", mode="before")
    @classmethod
    def _normalize_unpooled_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return normalize_postgres_url(value.strip())

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def resolved_local_storage_path(self) -> Path:
        raw_path = Path(self.local_storage_path)
        if raw_path.is_absolute():
            return raw_path
        return (BACKEND_DIR / raw_path).resolve()

    @property
    def migration_database_url(self) -> str:
        return self.database_url_unpooled or self.database_url

    @property
    def effective_s3_region(self) -> str | None:
        return self.s3_region or self.aws_region

    @property
    def effective_s3_endpoint_url(self) -> str | None:
        return self.s3_endpoint_url or self.aws_endpoint_url_s3

    @property
    def effective_s3_access_key_id(self) -> str | None:
        return self.s3_access_key_id or self.aws_access_key_id

    @property
    def effective_s3_secret_access_key(self) -> str | None:
        return self.s3_secret_access_key or self.aws_secret_access_key

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_url.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
