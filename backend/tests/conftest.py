from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.routes import get_storage
from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.main import create_app
from app.storage.local import LocalImageStorage


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test.db"
    storage_dir = tmp_path / "samples"
    storage_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        DATABASE_URL=f"sqlite:///{db_file}",
        LOCAL_STORAGE_PATH=str(storage_dir),
        MAX_UPLOAD_SIZE_MB=1,
    )


@pytest.fixture()
def db_session_factory(test_settings: Settings) -> Generator[sessionmaker[Session], None, None]:
    engine = create_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)
    try:
        yield factory
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def storage(test_settings: Settings) -> LocalImageStorage:
    return LocalImageStorage(base_dir=test_settings.resolved_local_storage_path)


@pytest.fixture()
def client(
    test_settings: Settings,
    db_session_factory: sessionmaker[Session],
    storage: LocalImageStorage,
) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_storage] = lambda: storage

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
