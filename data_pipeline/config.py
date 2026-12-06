from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
DATASET_DIR = REPO_ROOT / "dataset"

# Quality-control flag constants (used consistently across pipeline, metadata CSVs, and report)
FLAG_INVALID_OR_EMPTY = "FLAG_INVALID_OR_EMPTY"
FLAG_UNCERTAIN_CROPPING = "FLAG_UNCERTAIN_CROPPING"
FLAG_MULTIPLE_DIGITS = "FLAG_MULTIPLE_DIGITS"
FLAG_INCOMPLETE_DRAWING = "FLAG_INCOMPLETE_DRAWING"
FLAG_AMBIGUOUS_HANDWRITING = "FLAG_AMBIGUOUS_HANDWRITING"
FLAG_POTENTIALLY_INCORRECT_DIGIT = "FLAG_POTENTIALLY_INCORRECT_DIGIT"

QC_FLAG_DESCRIPTIONS = {
    FLAG_INVALID_OR_EMPTY: (
        "Corrupted/unreadable PNG, invalid metadata, blank or single-tap/point drawing "
        "(ink_ratio < 0.008 or bbox_max_span_ratio < 0.13), or solid black/over-filled canvas "
        "(ink_ratio > 0.45 or bg_median < 200)."
    ),
    FLAG_UNCERTAIN_CROPPING: (
        "Handwritten stroke touches the canvas boundary (potential stroke clipping), "
        "or substantial foreground ink sits outside the primary bounding box."
    ),
    FLAG_MULTIPLE_DIGITS: (
        "Two or more substantial disconnected ink components separated by a spatial gap, "
        "indicating multiple digits or split strokes requiring manual check."
    ),
    FLAG_INCOMPLETE_DRAWING: (
        "Passes minimum dot rejection but exhibits unusually small bounding span "
        "(bbox_max_span_ratio < 0.18) or very sparse ink (ink_ratio < 0.015)."
    ),
    FLAG_AMBIGUOUS_HANDWRITING: (
        "Extreme stroke density (ink_ratio > 0.22) or abnormal aspect ratio "
        "(aspect_ratio > 4.5 for non-'1' digits) suggesting scribble or ambiguous shape."
    ),
    FLAG_POTENTIALLY_INCORRECT_DIGIT: (
        "Conservative geometric heuristic mismatch against assigned label (e.g. wide loop-like "
        "aspect ratio on digit '1') or rejected during human-assisted verification."
    ),
}


@dataclass(frozen=True)
class PipelineConfig:
    repo_root: Path = REPO_ROOT
    dataset_dir: Path = DATASET_DIR
    raw_dir: Path = DATASET_DIR / "raw"
    processed_dir: Path = DATASET_DIR / "processed"
    rejected_dir: Path = DATASET_DIR / "rejected"
    metadata_dir: Path = DATASET_DIR / "metadata"
    exports_dir: Path = DATASET_DIR / "exports"

    # Existing read-only sources (never modified by this pipeline)
    existing_export_dir: Path = REPO_ROOT / "exported_dataset"
    existing_local_storage_dir: Path = REPO_ROOT / "storage" / "samples"

    # Validation thresholds (calibrated empirically on collected canvas PNGs)
    # Canvas PNGs are RGBA with white background (255) and black ink (0).
    ink_intensity_threshold: int = 55  # Inverted pixel >= 55 (i.e. gray <= 200) counts as ink
    min_ink_ratio: float = 0.008       # < 0.8% ink rejects points, dots, and minimal stray marks
    max_ink_ratio: float = 0.45        # > 45% ink catches filled/blacked-out canvases
    min_bg_median: int = 200           # Ensures predominantly light/white background
    min_bbox_span_ratio: float = 0.13  # < 13% of canvas width/height catches micro-marks

    # Quality-control warning thresholds (flagged for manual inspection, not auto-deleted)
    incomplete_span_ratio: float = 0.18
    incomplete_ink_ratio: float = 0.015
    ambiguous_ink_ratio: float = 0.22
    ambiguous_aspect_ratio: float = 4.5
    multi_component_min_area_ratio: float = 0.002
    multi_component_min_ink_share: float = 0.15
    multi_component_min_gap_ratio: float = 0.03

    # Cropping & 28x28 normalization parameters
    crop_padding_ratio: float = 0.12   # 12% proportional padding around detected digit bbox
    target_size: int = 28              # Final 28x28 ML tensor size
    inner_box_size: int = 20           # Longest side scaled to 20px (MNIST convention: 4px margin)

    # Reproducible dataset split parameters
    random_seed: int = 42
    train_ratio: float = 0.70
    val_ratio: float = 0.15
    test_ratio: float = 0.15
    download_workers: int = 24
