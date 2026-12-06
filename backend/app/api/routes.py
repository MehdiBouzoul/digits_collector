from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Response, UploadFile, status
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
from app.schemas.verification import (
    VerificationDecisionRequest,
    VerificationDecisionResponse,
    VerificationSampleResponse,
    VerificationStatsResponse,
)
from app.services.digit_selector import BalancedDigitSelector, DigitSelector
from app.services.image_validator import ImageValidationError
from app.services.sample_service import SamplePersistenceError, SampleService
from app.services.stats_service import get_community_stats
from app.services.verification_service import (
    SampleAlreadyReviewedError,
    SampleNotFoundError,
    VerificationPersistenceError,
    VerificationService,
)
from app.storage import ImageStorage, ImageStorageError, S3ImageStorage, get_image_storage

router = APIRouter(prefix="/api", tags=["digits"])


def get_digit_selector(db: Annotated[Session | None, Depends(get_db)]) -> DigitSelector:
    return BalancedDigitSelector(db=db)


@lru_cache(maxsize=4)
def _cached_s3_storage(
    s3_bucket: str,
    s3_region: str | None,
    s3_endpoint: str | None,
    s3_access_key: str | None,
    s3_secret_key: str | None,
    s3_prefix: str,
) -> S3ImageStorage:
    return S3ImageStorage(
        bucket=s3_bucket,
        region=s3_region,
        endpoint_url=s3_endpoint,
        access_key_id=s3_access_key,
        secret_access_key=s3_secret_key,
        key_prefix=s3_prefix,
    )


@lru_cache(maxsize=4)
def _cached_storage(
    backend: str,
    local_path: str,
    s3_bucket: str | None,
    s3_region: str | None,
    s3_endpoint: str | None,
    s3_access_key: str | None,
    s3_secret_key: str | None,
    s3_prefix: str,
) -> ImageStorage:
    return get_image_storage(get_settings())


def get_storage(settings: Annotated[Settings, Depends(get_settings)]) -> ImageStorage:
    try:
        if settings is get_settings():
            return _cached_storage(
                settings.storage_backend,
                str(settings.resolved_local_storage_path),
                settings.s3_bucket,
                settings.effective_s3_region,
                settings.effective_s3_endpoint_url,
                settings.effective_s3_access_key_id,
                settings.effective_s3_secret_access_key,
                settings.s3_key_prefix,
            )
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


def _is_missing_image_error(exc: ImageStorageError) -> bool:
    cause = exc.__cause__
    if isinstance(cause, FileNotFoundError):
        return True
    response = getattr(cause, "response", None)
    if isinstance(response, dict):
        code = str(response.get("Error", {}).get("Code", ""))
        http_status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"NoSuchKey", "404", "NotFound"} or http_status == 404:
            return True
    return False


@router.get(
    "/verification/next",
    response_model=VerificationSampleResponse,
    responses={status.HTTP_204_NO_CONTENT: {"description": "No pending samples left to review"}},
)
def get_next_verification_sample(
    db: Annotated[Session | None, Depends(get_db)],
) -> VerificationSampleResponse | Response:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured",
        )

    service = VerificationService(db=db)
    try:
        sample = service.get_next_pending_sample()
    except VerificationPersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc

    if sample is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return VerificationSampleResponse(
        id=sample.id,
        label=sample.label,
        image_url=f"/api/samples/{sample.id}/image",
    )


@router.get("/verification/stats", response_model=VerificationStatsResponse)
def get_verification_stats(
    db: Annotated[Session | None, Depends(get_db)],
) -> VerificationStatsResponse:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured",
        )

    service = VerificationService(db=db)
    try:
        stats = service.get_stats()
    except VerificationPersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc

    return VerificationStatsResponse(
        total_samples=stats.total_samples,
        pending_samples=stats.pending_samples,
        approved_samples=stats.approved_samples,
        rejected_samples=stats.rejected_samples,
    )


@router.get("/samples/{sample_id}/image")
def get_sample_image(
    sample_id: UUID,
    db: Annotated[Session | None, Depends(get_db)],
    storage: Annotated[ImageStorage, Depends(get_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Response:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured",
        )

    service = VerificationService(db=db)
    try:
        sample = service.get_sample(sample_id=sample_id)
    except VerificationPersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc

    if sample is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sample not found",
        )

    raw_bytes: bytes | None = None
    try:
        raw_bytes = storage.read_bytes(sample.image_path)
    except ImageStorageError as exc:
        if (
            _is_missing_image_error(exc)
            and settings.storage_backend == "local"
            and settings.s3_bucket
            and settings.effective_s3_access_key_id
            and settings.effective_s3_secret_access_key
        ):
            try:
                s3_fallback = _cached_s3_storage(
                    settings.s3_bucket,
                    settings.effective_s3_region,
                    settings.effective_s3_endpoint_url,
                    settings.effective_s3_access_key_id,
                    settings.effective_s3_secret_access_key,
                    settings.s3_key_prefix,
                )
                raw_bytes = s3_fallback.read_bytes(sample.image_path)
            except ImageStorageError as s3_exc:
                exc = s3_exc

        if raw_bytes is None:
            if _is_missing_image_error(exc):
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Sample image not found",
                ) from exc
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to read sample image",
            ) from exc

    return Response(
        content=raw_bytes,
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.post("/verification/{sample_id}/decision", response_model=VerificationDecisionResponse)
def submit_verification_decision(
    sample_id: UUID,
    payload: VerificationDecisionRequest,
    db: Annotated[Session | None, Depends(get_db)],
    x_reviewer_id: Annotated[str | None, Header(alias="X-Reviewer-ID")] = None,
) -> VerificationDecisionResponse:
    if db is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="DATABASE_URL is not configured",
        )

    service = VerificationService(db=db)
    reviewer_id = payload.reviewer_id or x_reviewer_id
    try:
        result = service.submit_decision(
            sample_id=sample_id,
            decision=payload.decision,
            reviewer_id=reviewer_id,
        )
    except SampleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sample not found",
        ) from exc
    except SampleAlreadyReviewedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except VerificationPersistenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc

    return VerificationDecisionResponse(
        id=result.id,
        label=result.label,
        verification_status=result.verification_status,
        verified_at=result.verified_at,
        verified_by=result.verified_by,
    )
