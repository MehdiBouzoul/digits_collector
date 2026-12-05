from collections.abc import Generator
import logging

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


def build_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
        )

    # Neon + PgBouncer: proactive pool recycling and TCP keepalives avoid stale-socket hangs
    # without incurring an extra SELECT 1 pre-ping round-trip on every request.
    return create_engine(
        database_url,
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=False,
        pool_recycle=240,
        pool_size=5,
        max_overflow=5,
        connect_args={
            "connect_timeout": 10,
            "keepalives": 1,
            "keepalives_idle": 30,
            "keepalives_interval": 5,
            "keepalives_count": 3,
        },
    )


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = get_settings()
        if not settings.database_url:
            raise RuntimeError("DATABASE_URL is not configured")
        _engine = build_engine(settings.database_url)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    try:
        session = get_session_factory()()
    except RuntimeError as exc:
        yield None  # type: ignore[misc]
        return
    try:
        yield session
    finally:
        session.close()


def check_database_health(db: Session | None) -> bool:
    if db is None:
        raise RuntimeError("DATABASE_URL is not configured")
    db.execute(text("SELECT 1"))
    return True


def warmup_database() -> None:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("Database warmup skipped: %s", exc)
