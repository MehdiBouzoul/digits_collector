from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import check_database_health, get_db
from app.schemas.digit import (
    CommunityStatsResponse,
    HealthResponse,
    NextDigitResponse,
    SampleCreatedResponse,
)
from app.services.digit_selector import BalancedDigitSelector, DigitSelector
from app.services.image_validator import ImageValidationError
from app.services.sample_service import SamplePersistenceError, SampleService
from app.services.stats_service import get_community_stats
from app.storage import ImageStorage, get_image_storage

router = APIRouter(prefix="/api", tags=["digits"])


def get_digit_selector(db: Annotated[Session | None, Depends(get_db)]) -> DigitSelector:
    return BalancedDigitSelector(db=db)


def get_storage(settings: Annotated[Settings, Depends(get_settings)]) -> ImageStorage:
    try:
        return get_image_storage(settings)
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Storage configuration error: {exc}",
        ) from exc


@router.get("/health", response_model=HealthResponse)
def health_check(db: Annotated[Session | None, Depends(get_db)]) -> HealthResponse:
    try:
        check_database_health(db)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return HealthResponse(status="ok", database="connected")


@router.get("/digits/next", response_model=NextDigitResponse)
def get_next_digit(
    selector: Annotated[DigitSelector, Depends(get_digit_selector)],
) -> NextDigitResponse:
    return NextDigitResponse(digit=selector.next_digit())


@router.get("/stats", response_model=CommunityStatsResponse)
def get_stats(db: Annotated[Session | None, Depends(get_db)]) -> CommunityStatsResponse:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured",
        )
    try:
        stats = get_community_stats(db)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc
    return CommunityStatsResponse(
        total_samples=stats.total_samples,
        today_samples=stats.today_samples,
    )


@router.post(
    "/samples",
    response_model=SampleCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_sample(
    label: Annotated[int, Form(ge=0, le=9)],
    image: Annotated[UploadFile, File(...)],
    db: Annotated[Session | None, Depends(get_db)],
    storage: Annotated[ImageStorage, Depends(get_storage)],
    selector: Annotated[DigitSelector, Depends(get_digit_selector)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SampleCreatedResponse:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured",
        )
    # Read with a 1-byte sentinel past max_upload_bytes to reject oversized uploads early.
    max_bytes = settings.max_upload_bytes
    raw_bytes = await image.read(max_bytes + 1)

    service = SampleService(db=db, storage=storage, max_upload_bytes=max_bytes)
    try:
        sample = service.collect_sample(label=label, raw_bytes=raw_bytes)
    except ImageValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except SamplePersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return SampleCreatedResponse(
        id=sample.id,
        label=sample.label,
        status=sample.status,
        next_digit=selector.next_digit(exclude_digit=sample.label),
    )
