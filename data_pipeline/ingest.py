from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys
import threading
from typing import Any

import pandas as pd
from sqlalchemy import text

from data_pipeline.config import BACKEND_DIR, PipelineConfig

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.core.database import get_engine  # noqa: E402
from app.storage.base import ImageStorageError  # noqa: E402
from app.storage.local import LocalImageStorage  # noqa: E402
from app.storage.s3 import S3ImageStorage  # noqa: E402


def _is_s3_not_found(exc: ImageStorageError) -> bool:
    cause = exc.__cause__
    response = getattr(cause, "response", None)
    if isinstance(response, dict):
        code = str(response.get("Error", {}).get("Code", ""))
        http_status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"NoSuchKey", "404", "NotFound"} or http_status == 404:
            return True
    return False


def _make_s3_getter(settings: Settings):
    if not (
        settings.s3_bucket
        and settings.effective_s3_access_key_id
        and settings.effective_s3_secret_access_key
    ):
        return None

    local_state = threading.local()
    init_lock = threading.Lock()

    def get_s3() -> S3ImageStorage:
        client = getattr(local_state, "client", None)
        if client is None:
            with init_lock:
                client = S3ImageStorage(
                    bucket=settings.s3_bucket or "",
                    region=settings.effective_s3_region,
                    endpoint_url=settings.effective_s3_endpoint_url,
                    access_key_id=settings.effective_s3_access_key_id,
                    secret_access_key=settings.effective_s3_secret_access_key,
                    key_prefix=settings.s3_key_prefix,
                )
            local_state.client = client
        return client

    return get_s3


def _read_source_bytes(
    row: dict[str, Any],
    cfg: PipelineConfig,
    local_storage: LocalImageStorage,
    get_s3,
) -> tuple[bytes | None, str]:
    """Locate unmodified PNG bytes from local cache/storage first, then Neon Object Storage (S3)."""
    image_path = str(row["image_path"] or "")
    filename = Path(image_path).name
    label = row["label"]

    # 1. Check read-only exported_dataset cache if present
    if filename and label is not None and 0 <= int(label) <= 9:
        cached_path = cfg.existing_export_dir / str(int(label)) / filename
        if cached_path.is_file() and cached_path.stat().st_size > 0:
            return cached_path.read_bytes(), "local_export_cache"

    # 2. Check local storage directory
    if image_path:
        try:
            if local_storage.exists(image_path):
                return local_storage.read_bytes(image_path), "local_storage"
        except ImageStorageError:
            pass

    # 3. Fetch from Neon Object Storage (S3)
    if get_s3 is not None and image_path:
        try:
            return get_s3().read_bytes(image_path), "neon_object_storage_s3"
        except ImageStorageError as exc:
            if _is_s3_not_found(exc):
                return None, "missing_in_storage"
            return None, f"storage_error:{exc}"

    return None, "missing_in_storage"


def ingest_from_neon(cfg: PipelineConfig) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Fetch metadata from Neon PostgreSQL and stage unmodified copies in dataset/raw/{0..9}/."""
    cfg.raw_dir.mkdir(parents=True, exist_ok=True)
    cfg.metadata_dir.mkdir(parents=True, exist_ok=True)
    for digit in range(10):
        (cfg.raw_dir / str(digit)).mkdir(parents=True, exist_ok=True)

    settings = get_settings()
    local_storage = LocalImageStorage(base_dir=settings.resolved_local_storage_path)
    get_s3 = _make_s3_getter(settings)

    with get_engine().connect() as conn:
        columns_rows = conn.execute(
            text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'digit_samples'"
            )
        ).scalars().all()
        available_cols = set(columns_rows)

        has_contributor_id = "contributor_id" in available_cols
        has_session_id = "session_id" in available_cols

        rows = (
            conn.execute(
                text(
                    "SELECT id::text AS sample_id, label, image_path, image_format, "
                    "width, height, created_at, status, "
                    "verification_status, verified_at, verified_by "
                    "FROM digit_samples "
                    "ORDER BY created_at ASC, id ASC"
                )
            )
            .mappings()
            .all()
        )
        decision_count = int(
            conn.execute(text("SELECT COUNT(*) FROM verification_decisions")).scalar_one()
        )

    records: list[dict[str, Any]] = []
    to_fetch: list[tuple[int, dict[str, Any], Path]] = []

    for idx, r in enumerate(rows):
        row_dict = dict(r)
        label = row_dict["label"]
        sample_id = row_dict["sample_id"]
        label_folder = str(int(label)) if label is not None and 0 <= int(label) <= 9 else "invalid_label"
        dst_dir = cfg.raw_dir / label_folder
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst_path = dst_dir / f"{sample_id}.png"

        rel_raw_path = str(dst_path.relative_to(cfg.dataset_dir))
        rec = {
            "sample_id": sample_id,
            "original_label": label,
            "db_image_path": row_dict["image_path"],
            "raw_image_path": rel_raw_path,
            "db_image_format": row_dict["image_format"],
            "db_width": row_dict["width"],
            "db_height": row_dict["height"],
            "collection_timestamp": (
                row_dict["created_at"].isoformat() if row_dict["created_at"] is not None else None
            ),
            "db_status": row_dict["status"],
            "human_verification_status": row_dict["verification_status"],
            "human_verified_at": (
                row_dict["verified_at"].isoformat() if row_dict["verified_at"] is not None else None
            ),
            "human_verified_by": row_dict["verified_by"],
            "final_verified_label": (
                label if row_dict["verification_status"] == "approved" else None
            ),
            "contributor_id": None,
            "session_id": None,
            "raw_file_exists": False,
            "source_origin": None,
        }
        records.append(rec)

        if dst_path.is_file() and dst_path.stat().st_size > 0:
            rec["raw_file_exists"] = True
            rec["source_origin"] = "raw_dir_cached"
        else:
            to_fetch.append((idx, row_dict, dst_path))

    if to_fetch:
        def _fetch_and_write(item: tuple[int, dict[str, Any], Path]):
            index, rdict, target = item
            raw_bytes, origin = _read_source_bytes(rdict, cfg, local_storage, get_s3)
            if raw_bytes is None:
                return index, False, origin
            tmp = target.with_name(f".{target.name}.tmp")
            tmp.write_bytes(raw_bytes)
            tmp.replace(target)
            return index, True, origin

        with ThreadPoolExecutor(max_workers=cfg.download_workers) as pool:
            futures = [pool.submit(_fetch_and_write, item) for item in to_fetch]
            for fut in as_completed(futures):
                index, ok, origin = fut.result()
                records[index]["raw_file_exists"] = ok
                records[index]["source_origin"] = origin

    raw_df = pd.DataFrame(records)
    raw_meta_path = cfg.metadata_dir / "raw_metadata.csv"
    raw_df.to_csv(raw_meta_path, index=False)

    ingest_info = {
        "total_db_rows": len(raw_df),
        "raw_files_staged": int(raw_df["raw_file_exists"].sum()) if len(raw_df) else 0,
        "missing_raw_files": int((~raw_df["raw_file_exists"]).sum()) if len(raw_df) else 0,
        "contributor_ids_available": has_contributor_id,
        "session_ids_available": has_session_id,
        "verification_decisions_table_rows": decision_count,
        "storage_backend_configured": settings.storage_backend,
        "s3_bucket_configured": bool(settings.s3_bucket),
    }
    return raw_df, ingest_info
