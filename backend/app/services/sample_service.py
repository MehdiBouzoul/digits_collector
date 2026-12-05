import logging
from uuid import uuid4

from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.digit_sample import DigitSample
from app.services.image_validator import ImageValidationError, validate_png_bytes
from app.storage.base import ImageStorage, ImageStorageError

logger = logging.getLogger(__name__)


class SamplePersistenceError(Exception):
    """Raised when saving the image or database record fails."""


class SampleService:
    """Coordinates validation, raw PNG persistence, and database metadata creation."""

    def __init__(self, db: Session, storage: ImageStorage, max_upload_bytes: int) -> None:
        self.db = db
        self.storage = storage
        self.max_upload_bytes = max_upload_bytes

    def _insert_sample(self, sample: DigitSample) -> None:
        self.db.add(sample)
        self.db.commit()

    def collect_sample(self, label: int, raw_bytes: bytes) -> DigitSample:
        if label < 0 or label > 9:
            raise ImageValidationError("Label must be an integer between 0 and 9.", status_code=422)

        metadata = validate_png_bytes(raw_bytes, max_upload_bytes=self.max_upload_bytes)
        sample_id = uuid4()

        # Persist raw PNG bytes first so no database row is ever written if storage fails.
        try:
            image_path = self.storage.save_png(sample_id=sample_id, data=raw_bytes)
        except ImageStorageError as exc:
            logger.exception("Image storage failed for sample %s", sample_id)
            raise SamplePersistenceError("Failed to store sample image.") from exc

        sample = DigitSample(
            id=sample_id,
            label=label,
            image_path=image_path,
            image_format="png",
            width=metadata.width,
            height=metadata.height,
            status="collected",
        )

        try:
            try:
                self._insert_sample(sample)
            except OperationalError:
                # Retry once on a fresh pooled connection if PgBouncer closed an idle socket.
                self.db.rollback()
                self._insert_sample(sample)
        except SQLAlchemyError as exc:
            self.db.rollback()
            logger.exception("Database commit failed for sample %s; cleaning up %s", sample_id, image_path)
            try:
                self.storage.delete(image_path)
            except ImageStorageError:
                logger.exception("Failed to clean up orphaned image %s after DB error", image_path)
            raise SamplePersistenceError("Failed to save sample metadata.") from exc

        return sample
