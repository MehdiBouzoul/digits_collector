#   How to Execute It

#   From the project root (or inside backend/ with .venv activated):

#     backend/

#   (If your backend .venv is already activated, simply run python backend/export_images.py or
#   python export_images.py from backend/.)

#   Where Results Are Saved``

#   • Output folder: /home/mehdi/00. Year 4/ENSIA/DL/digits/exported_dataset/

import argparse
import csv
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.database import get_engine
from app.storage.base import ImageStorageError
from app.storage.local import LocalImageStorage
from app.storage.s3 import S3ImageStorage


def _is_s3_not_found(exc: ImageStorageError) -> bool:
    """Return True when an ImageStorageError wraps an S3 404 / NoSuchKey response."""
    cause = exc.__cause__
    response = getattr(cause, "response", None)
    if isinstance(response, dict):
        code = str(response.get("Error", {}).get("Code", ""))
        status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"NoSuchKey", "404", "NotFound"} or status == 404:
            return True
    return False


def _make_s3_getter(settings: Settings) -> Callable[[], S3ImageStorage] | None:
    """Create a thread-local S3ImageStorage factory when S3 credentials are configured."""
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
            # boto3 default session creation is not thread-safe without locking.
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


def _fetch_image_bytes(
    image_path: str,
    local: LocalImageStorage,
    get_s3: Callable[[], S3ImageStorage] | None,
    max_attempts: int = 3,
) -> bytes | None:
    """Load raw PNG bytes from local storage first, falling back to S3 with retries."""
    try:
        if local.exists(image_path):
            return local.read_bytes(image_path)
    except ImageStorageError:
        # Keys with non-local prefixes (e.g. custom S3 prefixes) fall back to S3.
        pass

    if get_s3 is None:
        return None

    for attempt in range(1, max_attempts + 1):
        try:
            return get_s3().read_bytes(image_path)
        except ImageStorageError as exc:
            if _is_s3_not_found(exc):
                return None
            if attempt == max_attempts:
                raise
            time.sleep(0.2 * (2 ** (attempt - 1)))

    return None


def _export_one(
    idx: int,
    row: Any,
    dst_file: Path,
    local: LocalImageStorage,
    get_s3: Callable[[], S3ImageStorage] | None,
) -> tuple[int, list[Any] | None]:
    """Fetch a single image and atomically write it to dst_file."""
    image_path = row["image_path"]
    raw_bytes = _fetch_image_bytes(image_path, local, get_s3)
    if raw_bytes is None:
        return idx, None

    tmp_file = dst_file.with_name(f".{dst_file.name}.tmp")
    tmp_file.write_bytes(raw_bytes)
    tmp_file.replace(dst_file)

    filename = Path(image_path).name
    csv_row = [
        row["id"],
        row["label"],
        f"{row['label']}/{filename}",
        row["width"],
        row["height"],
        row["created_at"],
    ]
    return idx, csv_row


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export collected digit sample images and labels.csv.")
    parser.add_argument(
        "--workers",
        type=int,
        default=32,
        help="Number of concurrent download workers (default: 32).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-fetch and overwrite files that already exist in exported_dataset/.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_settings()

    get_s3 = _make_s3_getter(settings)
    local = LocalImageStorage(base_dir=settings.resolved_local_storage_path)

    out_dir = REPO_ROOT / "exported_dataset"
    out_dir.mkdir(parents=True, exist_ok=True)

    with get_engine().connect() as conn:
        rows = conn.execute(
            text(
                "SELECT id::text, label, image_path, width, height, created_at "
                "FROM digit_samples WHERE status = 'collected' ORDER BY created_at"
            )
        ).mappings().all()

    for label in {str(r["label"]) for r in rows}:
        (out_dir / label).mkdir(parents=True, exist_ok=True)

    results: list[list[Any] | None] = [None] * len(rows)
    to_fetch: list[tuple[int, Any, Path]] = []
    cached_count = 0

    for idx, r in enumerate(rows):
        filename = Path(r["image_path"]).name
        dst_file = out_dir / str(r["label"]) / filename
        if not args.force and dst_file.is_file() and dst_file.stat().st_size > 0:
            results[idx] = [
                r["id"],
                r["label"],
                f"{r['label']}/{filename}",
                r["width"],
                r["height"],
                r["created_at"],
            ]
            cached_count += 1
        else:
            to_fetch.append((idx, r, dst_file))

    fetched_count = 0
    missing_count = 0

    if to_fetch:
        total_to_fetch = len(to_fetch)
        print(f"Already on disk: {cached_count} | Fetching remaining {total_to_fetch} images with {args.workers} workers...")
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
            futures = [
                executor.submit(_export_one, idx, r, dst_file, local, get_s3)
                for idx, r, dst_file in to_fetch
            ]
            for completed, future in enumerate(as_completed(futures), start=1):
                idx, csv_row = future.result()
                if csv_row is None:
                    missing_count += 1
                else:
                    results[idx] = csv_row
                    fetched_count += 1

                if completed % 500 == 0 or completed == total_to_fetch:
                    print(f"Progress: {completed}/{total_to_fetch} processed ({fetched_count} fetched, {missing_count} missing)")

    csv_path = out_dir / "labels.csv"
    tmp_csv_path = out_dir / ".labels.csv.tmp"
    with open(tmp_csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "label", "file", "width", "height", "created_at"])
        for csv_row in results:
            if csv_row is not None:
                writer.writerow(csv_row)
    tmp_csv_path.replace(csv_path)

    exported_count = cached_count + fetched_count
    print(
        f"Total DB rows: {len(rows)} | Exported: {exported_count} "
        f"(Fetched: {fetched_count}, Already on disk: {cached_count}) | Missing: {missing_count}"
    )
    print(f"Output folder: {out_dir.resolve()}")
    print(f"Labels CSV: {csv_path.resolve()}")


if __name__ == "__main__":
    main()
