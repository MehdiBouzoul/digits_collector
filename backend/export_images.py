#   How to Execute It

#   From the project root (or inside backend/ with .venv activated):

#     backend/.venv/bin/python backend/export_images.py

#   (If your backend .venv is already activated, simply run python backend/export_images.py or
#   python export_images.py from backend/.)

#   Where Results Are Saved

#   • Output folder: /home/mehdi/00. Year 4/ENSIA/DL/digits/exported_dataset/

import csv
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import get_engine
from app.storage.local import LocalImageStorage
from app.storage.s3 import S3ImageStorage


def main() -> None:
    settings = get_settings()

    s3: S3ImageStorage | None = None
    if settings.s3_bucket and settings.effective_s3_access_key_id and settings.effective_s3_secret_access_key:
        s3 = S3ImageStorage(
            bucket=settings.s3_bucket,
            region=settings.effective_s3_region,
            endpoint_url=settings.effective_s3_endpoint_url,
            access_key_id=settings.effective_s3_access_key_id,
            secret_access_key=settings.effective_s3_secret_access_key,
            key_prefix=settings.s3_key_prefix,
        )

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

    exported_count = 0
    missing_count = 0

    with open(out_dir / "labels.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "label", "file", "width", "height", "created_at"])

        for r in rows:
            image_path = r["image_path"]
            raw_bytes: bytes | None = None

            if s3 is not None and s3.exists(image_path):
                raw_bytes = s3.read_bytes(image_path)
            elif local.exists(image_path):
                raw_bytes = local.read_bytes(image_path)

            if raw_bytes is None:
                missing_count += 1
                continue

            dst_dir = out_dir / str(r["label"])
            dst_dir.mkdir(parents=True, exist_ok=True)
            filename = Path(image_path).name
            (dst_dir / filename).write_bytes(raw_bytes)
            writer.writerow(
                [r["id"], r["label"], f"{r['label']}/{filename}", r["width"], r["height"], r["created_at"]]
            )
            exported_count += 1

    print(f"Total DB rows: {len(rows)} | Exported: {exported_count} | Missing: {missing_count}")
    print(f"Output folder: {out_dir.resolve()}")
    print(f"Labels CSV: {(out_dir / 'labels.csv').resolve()}")


if __name__ == "__main__":
    main()
