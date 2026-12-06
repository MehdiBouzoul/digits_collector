from __future__ import annotations

import hashlib
import shutil
from typing import Any

import cv2
import numpy as np
import pandas as pd
from PIL import Image, UnidentifiedImageError

from data_pipeline.config import (
    FLAG_AMBIGUOUS_HANDWRITING,
    FLAG_INCOMPLETE_DRAWING,
    FLAG_INVALID_OR_EMPTY,
    FLAG_MULTIPLE_DIGITS,
    FLAG_POTENTIALLY_INCORRECT_DIGIT,
    FLAG_UNCERTAIN_CROPPING,
    PipelineConfig,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _to_grayscale_white_bg(img: np.ndarray) -> np.ndarray | None:
    """Convert BGR / BGRA / Grayscale OpenCV image into 8-bit grayscale on a white background."""
    if img is None or img.size == 0:
        return None
    if img.ndim == 2:
        return img.astype(np.uint8)
    if img.ndim == 3 and img.shape[2] == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if img.ndim == 3 and img.shape[2] == 4:
        bgr = img[:, :, :3].astype(np.float32)
        alpha = img[:, :, 3:4].astype(np.float32) / 255.0
        composited = bgr * alpha + 255.0 * (1.0 - alpha)
        return cv2.cvtColor(np.clip(composited, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY)
    return None


def _center_of_mass_shift(patch: np.ndarray) -> tuple[int, int]:
    """Compute bounded integer shift to align intensity center of mass to (13.5, 13.5)."""
    total = float(patch.sum())
    if total <= 0.0:
        return 0, 0
    ys, xs = np.indices(patch.shape, dtype=np.float32)
    cy = float((ys * patch).sum() / total)
    cx = float((xs * patch).sum() / total)
    target = (patch.shape[0] - 1) / 2.0
    return int(round(target - cy)), int(round(target - cx))


def _crop_and_normalize_digit(
    inv: np.ndarray,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    cfg: PipelineConfig,
) -> tuple[np.ndarray, np.ndarray]:
    """Crop digit with proportional padding and normalize to 28x28 float32 in [0.0, 1.0]."""
    h, w = inv.shape
    bw = x1 - x0 + 1
    bh = y1 - y0 + 1
    pad = max(2, int(round(max(bw, bh) * cfg.crop_padding_ratio)))

    cx0 = max(0, x0 - pad)
    cy0 = max(0, y0 - pad)
    cx1 = min(w, x1 + 1 + pad)
    cy1 = min(h, y1 + 1 + pad)
    crop = inv[cy0:cy1, cx0:cx1]

    ch, cw = crop.shape
    if ch == 0 or cw == 0:
        raise ValueError("Empty crop region")

    scale = cfg.inner_box_size / float(max(ch, cw))
    new_w = max(1, min(cfg.inner_box_size, int(round(cw * scale))))
    new_h = max(1, min(cfg.inner_box_size, int(round(ch * scale))))

    # INTER_AREA prevents aliasing when downsampling high-DPR canvas drawings to 20px.
    resized = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    canvas = np.zeros((cfg.target_size, cfg.target_size), dtype=np.float32)

    top = (cfg.target_size - new_h) // 2
    left = (cfg.target_size - new_w) // 2
    canvas[top : top + new_h, left : left + new_w] = resized

    dy, dx = _center_of_mass_shift(canvas)
    # Clamp shift so strokes never clip past the 28x28 edges.
    dy = max(-top, min(cfg.target_size - (top + new_h), dy))
    dx = max(-left, min(cfg.target_size - (left + new_w), dx))

    if dy != 0 or dx != 0:
        shifted = np.zeros_like(canvas)
        shifted[top + dy : top + dy + new_h, left + dx : left + dx + new_w] = resized
        canvas = shifted

    canvas = np.clip(canvas, 0.0, 1.0).astype(np.float32)
    png_uint8 = np.clip(np.round(canvas * 255.0), 0, 255).astype(np.uint8)
    return canvas, png_uint8


def run_validation_and_processing(
    raw_df: pd.DataFrame,
    cfg: PipelineConfig,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, np.ndarray]]:
    """Inspect, validate, crop, and normalize all raw samples without modifying original PNGs."""
    # Reset derived output directories (never raw_dir) so re-runs with tighter thresholds leave no stale files.
    if cfg.processed_dir.exists():
        shutil.rmtree(cfg.processed_dir)
    if cfg.rejected_dir.exists():
        shutil.rmtree(cfg.rejected_dir)

    cfg.processed_dir.mkdir(parents=True, exist_ok=True)
    cfg.rejected_dir.mkdir(parents=True, exist_ok=True)
    for digit in range(10):
        (cfg.processed_dir / str(digit)).mkdir(parents=True, exist_ok=True)

    seen_hashes: dict[str, str] = {}
    processed_rows: list[dict[str, Any]] = []
    cleaning_rows: list[dict[str, Any]] = []
    normalized_arrays: dict[str, np.ndarray] = {}

    for row in raw_df.to_dict(orient="records"):
        sample_id = str(row["sample_id"])
        raw_rel = str(row["raw_image_path"])
        raw_path = cfg.dataset_dir / raw_rel
        orig_label = row["original_label"]
        human_status = row["human_verification_status"]

        flags: list[str] = []
        rejection_reason: str | None = None
        validation_status = "valid"
        sha256_hex: str | None = None
        duplicate_of: str | None = None
        actual_w: int | None = None
        actual_h: int | None = None
        ink_ratio: float | None = None
        bbox_span_ratio: float | None = None
        component_count: int = 0
        processed_rel_path: str | None = None
        rejected_rel_path: str | None = None
        cropped_ok = False
        normalized_ok = False

        def _reject(reason: str, copy_file: bool = True) -> None:
            nonlocal validation_status, rejection_reason, rejected_rel_path
            validation_status = "rejected"
            rejection_reason = reason
            if copy_file and raw_path.is_file():
                dst = cfg.rejected_dir / f"{sample_id}.png"
                if not dst.exists():
                    shutil.copy2(raw_path, dst)
                rejected_rel_path = str(dst.relative_to(cfg.dataset_dir))

        # 1. File existence & metadata checks
        if not bool(row["raw_file_exists"]) or not raw_path.is_file():
            flags.append(FLAG_INVALID_OR_EMPTY)
            _reject("missing_raw_file", copy_file=False)
        elif row["db_status"] != "collected":
            flags.append(FLAG_INVALID_OR_EMPTY)
            _reject(f"non_collected_status:{row['db_status']}")
        elif orig_label is None or not (0 <= int(orig_label) <= 9):
            flags.append(FLAG_INVALID_OR_EMPTY)
            _reject("invalid_label")
        else:
            raw_bytes = raw_path.read_bytes()
            sha256_hex = hashlib.sha256(raw_bytes).hexdigest()

            if len(raw_bytes) == 0 or not raw_bytes.startswith(PNG_MAGIC):
                flags.append(FLAG_INVALID_OR_EMPTY)
                _reject("invalid_png_signature")
            else:
                # 2. Verify PNG decode integrity with PIL + OpenCV
                pil_ok = True
                try:
                    with Image.open(raw_path) as pil_im:
                        pil_im.verify()
                    with Image.open(raw_path) as pil_im2:
                        pil_im2.load()
                except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
                    pil_ok = False

                cv_img = cv2.imread(str(raw_path), cv2.IMREAD_UNCHANGED) if pil_ok else None
                gray = _to_grayscale_white_bg(cv_img) if cv_img is not None else None

                if not pil_ok or gray is None:
                    flags.append(FLAG_INVALID_OR_EMPTY)
                    _reject("corrupted_png_image")
                else:
                    actual_h, actual_w = gray.shape
                    db_w = row["db_width"]
                    db_h = row["db_height"]
                    if db_w != actual_w or db_h != actual_h or row["db_image_format"] != "png":
                        flags.append(FLAG_INVALID_OR_EMPTY)
                        _reject("metadata_dimension_or_format_mismatch")
                    elif sha256_hex in seen_hashes:
                        duplicate_of = seen_hashes[sha256_hex]
                        _reject("exact_duplicate")
                    else:
                        seen_hashes[sha256_hex] = sample_id
                        bg_median = int(np.median(gray))
                        inv = 255 - gray
                        mask = (inv >= cfg.ink_intensity_threshold).astype(np.uint8)
                        ink_pixels = int(mask.sum())
                        ink_ratio = float(ink_pixels / gray.size)

                        if bg_median < cfg.min_bg_median:
                            flags.append(FLAG_INVALID_OR_EMPTY)
                            _reject("dark_or_overfilled_background")
                        elif ink_pixels == 0:
                            flags.append(FLAG_INVALID_OR_EMPTY)
                            _reject("empty_blank_canvas")
                        elif ink_ratio > cfg.max_ink_ratio:
                            flags.append(FLAG_INVALID_OR_EMPTY)
                            _reject("overfilled_scribble_canvas")
                        else:
                            ys, xs = np.where(mask > 0)
                            y0, y1 = int(ys.min()), int(ys.max())
                            x0, x1 = int(xs.min()), int(xs.max())
                            bw = x1 - x0 + 1
                            bh = y1 - y0 + 1
                            bbox_span_ratio = float(max(bw / actual_w, bh / actual_h))

                            if (
                                ink_ratio < cfg.min_ink_ratio
                                or bbox_span_ratio < cfg.min_bbox_span_ratio
                            ):
                                flags.append(FLAG_INVALID_OR_EMPTY)
                                _reject("almost_empty_or_dot")
                            else:
                                # Connected-component analysis for QC flags & safe cropping
                                num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(
                                    mask, connectivity=8
                                )
                                min_comp_area = max(
                                    cfg.multi_component_min_area_ratio * gray.size,
                                    cfg.multi_component_min_ink_share * ink_pixels,
                                )
                                substantial = [
                                    k
                                    for k in range(1, num_labels)
                                    if stats[k, cv2.CC_STAT_AREA] >= min_comp_area
                                ]
                                component_count = len(substantial)

                                if len(substantial) >= 2:
                                    # Sort by area desc and check gap between the 2 largest components
                                    substantial_sorted = sorted(
                                        substantial,
                                        key=lambda k: int(stats[k, cv2.CC_STAT_AREA]),
                                        reverse=True,
                                    )
                                    a, b = substantial_sorted[0], substantial_sorted[1]
                                    ax0 = int(stats[a, cv2.CC_STAT_LEFT])
                                    ay0 = int(stats[a, cv2.CC_STAT_TOP])
                                    ax1 = ax0 + int(stats[a, cv2.CC_STAT_WIDTH])
                                    ay1 = ay0 + int(stats[a, cv2.CC_STAT_HEIGHT])
                                    bx0 = int(stats[b, cv2.CC_STAT_LEFT])
                                    by0 = int(stats[b, cv2.CC_STAT_TOP])
                                    bx1 = bx0 + int(stats[b, cv2.CC_STAT_WIDTH])
                                    by1 = by0 + int(stats[b, cv2.CC_STAT_HEIGHT])

                                    horiz_gap = max(0, max(ax0, bx0) - min(ax1, bx1))
                                    vert_gap = max(0, max(ay0, by0) - min(ay1, by1))
                                    if (
                                        horiz_gap >= cfg.multi_component_min_gap_ratio * actual_w
                                        or vert_gap >= cfg.multi_component_min_gap_ratio * actual_h
                                    ):
                                        flags.append(FLAG_MULTIPLE_DIGITS)

                                if x0 == 0 or y0 == 0 or x1 == actual_w - 1 or y1 == actual_h - 1:
                                    flags.append(FLAG_UNCERTAIN_CROPPING)

                                if (
                                    bbox_span_ratio < cfg.incomplete_span_ratio
                                    or ink_ratio < cfg.incomplete_ink_ratio
                                ):
                                    flags.append(FLAG_INCOMPLETE_DRAWING)

                                aspect_ratio = max(bw / max(bh, 1), bh / max(bw, 1))
                                if ink_ratio > cfg.ambiguous_ink_ratio or (
                                    int(orig_label) != 1 and aspect_ratio > cfg.ambiguous_aspect_ratio
                                ):
                                    flags.append(FLAG_AMBIGUOUS_HANDWRITING)

                                if (
                                    int(orig_label) == 1
                                    and (bw / max(bh, 1)) > 0.90
                                    and ink_ratio > 0.06
                                ) or human_status == "rejected":
                                    flags.append(FLAG_POTENTIALLY_INCORRECT_DIGIT)

                                # Crop & normalize to 28x28
                                try:
                                    norm_arr, png_u8 = _crop_and_normalize_digit(
                                        inv, x0, y0, x1, y1, cfg
                                    )
                                    cropped_ok = True
                                    out_path = (
                                        cfg.processed_dir / str(int(orig_label)) / f"{sample_id}.png"
                                    )
                                    cv2.imwrite(str(out_path), png_u8)
                                    processed_rel_path = str(out_path.relative_to(cfg.dataset_dir))
                                    normalized_arrays[sample_id] = norm_arr
                                    normalized_ok = True
                                except Exception:
                                    flags.append(FLAG_UNCERTAIN_CROPPING)
                                    _reject("cropping_or_normalization_failed")

        if human_status == "rejected" and raw_path.is_file() and rejected_rel_path is None:
            # Copy human-rejected image to rejected/ for inspection without overwriting automated status
            dst = cfg.rejected_dir / f"{sample_id}.png"
            if not dst.exists():
                shutil.copy2(raw_path, dst)
            rejected_rel_path = str(dst.relative_to(cfg.dataset_dir))

        flags_str = ";".join(sorted(set(flags)))
        flagged_for_manual_inspection = len(flags) > 0

        processed_rows.append(
            {
                "sample_id": sample_id,
                "raw_image_path": raw_rel,
                "processed_image_path": processed_rel_path,
                "rejected_image_path": rejected_rel_path,
                "original_label": orig_label,
                "final_verified_label": row["final_verified_label"],
                "contributor_id": row["contributor_id"],
                "session_id": row["session_id"],
                "collection_timestamp": row["collection_timestamp"],
                "validation_status": validation_status,
                "rejection_reason": rejection_reason,
                "human_verification_status": human_status,
                "human_verified_at": row["human_verified_at"],
                "human_verified_by": row["human_verified_by"],
                "cropped_successfully": cropped_ok,
                "normalized_successfully": normalized_ok,
                "flagged_for_manual_inspection": flagged_for_manual_inspection,
                "qc_flags": flags_str,
                "actual_width": actual_w,
                "actual_height": actual_h,
                "ink_ratio": round(ink_ratio, 6) if ink_ratio is not None else None,
                "bbox_max_span_ratio": round(bbox_span_ratio, 6) if bbox_span_ratio is not None else None,
                "substantial_components": component_count,
                "sha256": sha256_hex,
                "duplicate_of_sample_id": duplicate_of,
                "split": None,
            }
        )

        if validation_status == "rejected" or flagged_for_manual_inspection:
            cleaning_rows.append(
                {
                    "sample_id": sample_id,
                    "original_label": orig_label,
                    "validation_status": validation_status,
                    "rejection_reason": rejection_reason,
                    "human_verification_status": human_status,
                    "qc_flags": flags_str,
                    "ink_ratio": round(ink_ratio, 6) if ink_ratio is not None else None,
                    "bbox_max_span_ratio": round(bbox_span_ratio, 6) if bbox_span_ratio is not None else None,
                    "duplicate_of_sample_id": duplicate_of,
                    "raw_image_path": raw_rel,
                }
            )

    processed_df = pd.DataFrame(processed_rows)
    cleaning_df = pd.DataFrame(cleaning_rows)
    return processed_df, cleaning_df, normalized_arrays
