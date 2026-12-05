import io
from uuid import UUID

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes import get_storage
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.digit_sample import DigitSample
from app.storage.base import ImageStorage, ImageStorageError
from app.storage.local import LocalImageStorage


def make_drawn_png_bytes(width: int = 128, height: int = 128) -> bytes:
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.line([(20, 20), (100, 100)], fill="black", width=8)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_blank_png_bytes(width: int = 128, height: int = 128) -> bytes:
    image = Image.new("RGB", (width, height), "white")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_jpeg_bytes(width: int = 64, height: int = 64) -> bytes:
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.line([(10, 10), (50, 50)], fill="black", width=4)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue()


def test_accepts_valid_png_preserves_original_bytes_and_creates_db_record(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    storage: LocalImageStorage,
) -> None:
    original_bytes = make_drawn_png_bytes(180, 220)

    response = client.post(
        "/api/samples",
        data={"label": "7"},
        files={"image": ("digit.png", original_bytes, "image/png")},
    )

    assert response.status_code == 201
    payload = response.json()
    sample_id = UUID(payload["id"])
    assert payload["label"] == 7
    assert payload["status"] == "collected"
    assert isinstance(payload["next_digit"], int)
    assert 0 <= payload["next_digit"] <= 9

    expected_path = f"samples/{sample_id}.png"
    assert storage.exists(expected_path)
    assert storage.read_bytes(expected_path) == original_bytes

    with db_session_factory() as session:
        record = session.scalar(select(DigitSample).where(DigitSample.id == sample_id))
        assert record is not None
        assert record.label == 7
        assert record.image_path == expected_path
        assert record.image_format == "png"
        assert record.width == 180
        assert record.height == 220
        assert record.status == "collected"
        assert record.created_at is not None


def test_rejects_invalid_labels(client: TestClient, storage: LocalImageStorage) -> None:
    png_bytes = make_drawn_png_bytes()
    for invalid_label in ("-1", "10", "abc"):
        response = client.post(
            "/api/samples",
            data={"label": invalid_label},
            files={"image": ("digit.png", png_bytes, "image/png")},
        )
        assert response.status_code == 422

    assert list(storage.base_dir.glob("*.png")) == []


def test_rejects_empty_file_and_blank_canvas(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    storage: LocalImageStorage,
) -> None:
    empty_resp = client.post(
        "/api/samples",
        data={"label": "3"},
        files={"image": ("digit.png", b"", "image/png")},
    )
    assert empty_resp.status_code == 400

    blank_resp = client.post(
        "/api/samples",
        data={"label": "3"},
        files={"image": ("digit.png", make_blank_png_bytes(), "image/png")},
    )
    assert blank_resp.status_code == 400

    assert list(storage.base_dir.glob("*.png")) == []
    with db_session_factory() as session:
        assert session.scalars(select(DigitSample)).all() == []


def test_rejects_invalid_image_formats_even_with_png_filename(
    client: TestClient,
    storage: LocalImageStorage,
) -> None:
    for bad_bytes in (make_jpeg_bytes(), b"not-a-png", b"\x89PNG\r\n\x1a\ncorrupt"):
        response = client.post(
            "/api/samples",
            data={"label": "2"},
            files={"image": ("fake.png", bad_bytes, "image/png")},
        )
        assert response.status_code == 400

    assert list(storage.base_dir.glob("*.png")) == []


def test_rejects_oversized_upload(client: TestClient, test_settings: Settings) -> None:
    tiny_settings = Settings(
        DATABASE_URL=test_settings.database_url,
        LOCAL_STORAGE_PATH=str(test_settings.resolved_local_storage_path),
        MAX_UPLOAD_SIZE_MB=1,
    )
    # Override max_upload_bytes via custom test settings object with 1 MB limit; upload > 1 MB.
    oversized_bytes = b"\x89PNG\r\n\x1a\n" + (b"0" * (tiny_settings.max_upload_bytes + 100))
    client.app.dependency_overrides[get_settings] = lambda: tiny_settings

    response = client.post(
        "/api/samples",
        data={"label": "4"},
        files={"image": ("big.png", oversized_bytes, "image/png")},
    )
    assert response.status_code == 413


def test_handles_storage_error_without_creating_db_record(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
) -> None:
    class FailingStorage(ImageStorage):
        def save_png(self, sample_id: UUID, data: bytes) -> str:
            raise ImageStorageError("disk full")

        def delete(self, image_path: str) -> None:
            pass

        def exists(self, image_path: str) -> bool:
            return False

        def read_bytes(self, image_path: str) -> bytes:
            return b""

    client.app.dependency_overrides[get_storage] = lambda: FailingStorage()
    response = client.post(
        "/api/samples",
        data={"label": "5"},
        files={"image": ("digit.png", make_drawn_png_bytes(), "image/png")},
    )

    assert response.status_code == 500
    with db_session_factory() as session:
        assert session.scalars(select(DigitSample)).all() == []


def test_handles_database_error_and_cleans_up_uploaded_file(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    storage: LocalImageStorage,
) -> None:
    def failing_db_override():
        session = db_session_factory()

        def fail_commit():
            raise SQLAlchemyError("db write failed")

        session.commit = fail_commit  # type: ignore[method-assign]
        try:
            yield session
        finally:
            session.close()

    client.app.dependency_overrides[get_db] = failing_db_override
    response = client.post(
        "/api/samples",
        data={"label": "9"},
        files={"image": ("digit.png", make_drawn_png_bytes(), "image/png")},
    )

    assert response.status_code == 500
    assert list(storage.base_dir.glob("*.png")) == []
    with db_session_factory() as session:
        assert session.scalars(select(DigitSample)).all() == []
