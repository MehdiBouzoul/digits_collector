# Handwritten Digit Dataset — Automated Cleaning, Preparation & Quality-Control Technical Report

**Project:** Handwritten Digit Collection & Verification Platform (`0–9`)  
**Pipeline Entrypoints:** `data_pipeline/run_pipeline.py` → `data_pipeline/finalize_manual_review.py`  
**Analysis Notebook:** `notebooks/dataset_analysis.ipynb`  
**Final Dataset Snapshot:** `2026-12-06` (`11,305` collected samples → `10,714` final ML-ready samples)

---

## Executive Summary & Visual Pipeline Summary

This report documents the end-to-end collection architecture, raw storage, empirical inspection, automated cleaning and OpenCV normalization pipeline, two-stage human-assisted verification (now completed through Stage 2 manual review), data-leakage prevention, final statistical audit, strengths, and limitations of the handwritten digit dataset (`0–9`).

```mermaid
flowchart LR
    A["1. Data Collection & Ingestion<br/>11,305 samples (Neon DB + Object Storage)<br/>Raw PNGs preserved in dataset/raw/"] --> B["2. Automated Inspection & Validation<br/>0.008 < ink < 0.45, span >= 0.13<br/>11,146 valid"]
    B -->|"159 auto-rejected<br/>(152 dots, 4 dups, 3 dark)"| R1["Quarantined in dataset/rejected/"]
    B --> C["3. OpenCV Crop & 28x28 Normalization<br/>12% pad, 20x20 box, COM centered<br/>11,146 normalized PNGs"]
    C --> D["4. Two-Stage Human Verification<br/>Stage 1: 394 web reviews (377 ok, 17 rej)<br/>Stage 2: Team visual review of 11,146<br/>10,720 kept | 426 deleted"]
    D -->|"426 Stage 2 deleted<br/>+ 6 Stage 1 community-rej"| R2["591 total quarantined in dataset/rejected/<br/>(159 auto + 432 human)"]
    D --> E["5. Reproducible Split & Export (seed=42)<br/>10,714 final ML samples (float32 [0,1])<br/>Train: 7,499 | Val: 1,607 | Test: 1,608"]
```

*(See generated diagram: [pipeline_funnel.png](figures/pipeline_funnel.png))*

### End-to-End Steps Performed
1. **Web Collection (`frontend/` + `backend/`):** Contributors drew digits `0–9` on an HTML5 Canvas against balanced platform-assigned prompts; unmodified `RGBA` PNGs were saved in Neon Object Storage and metadata in Neon PostgreSQL.
2. **Raw Ingestion (`data_pipeline/ingest.py`):** Queried all **11,305** rows from Neon PostgreSQL and staged byte-identical copies into `dataset/raw/{0..9}/` (`0` missing).
3. **Automated Cleaning & Threshold Calibration (`data_pipeline/validate_and_process.py`):** Checked PNG integrity, metadata consistency, exact SHA-256 duplicates (`4`), overfilled dark canvases (`3`), and almost-empty/dot submissions (`152` rejected after raising `min_ink_ratio` from `0.004` to **`0.008`** and `min_bbox_span_ratio` from `0.08` to **`0.13`** based on visual inspection of residual point images).
4. **OpenCV Cropping & `28 × 28` Normalization:** Detected tight foreground bounding boxes ($I \ge 55$ on inverted grayscale), applied `12%` proportional padding, resized preserving aspect ratio (`cv2.INTER_AREA` into `20 × 20`), centered by intensity center of mass into `28 × 28` (`[0.0, 1.0]`), and saved `11,146` grayscale PNGs in `dataset/processed/{0..9}/`.
5. **Two-Stage Human Verification:**
   - **Stage 1 (Platform Users):** Community reviewers evaluated `394` samples via the **Data Verification** swipe/button interface (`377` approved, `17` rejected, `10,911` pending across `14` anonymous reviewers).
   - **Stage 2 (Project Team Visual Inspection):** The project team visually reviewed all `11,146` processed images in `dataset/processed/{0..9}/` and deleted **`426`** irrelevant or mislabeled images (`10,720` kept).
6. **Final Reconciliation, Splitting & Export (`data_pipeline/finalize_manual_review.py` + `split.py`):** Quarantined the `426` Stage 2 deletions in `dataset/rejected/` (without touching `dataset/raw/`), excluded `6` remaining Stage 1 community-rejected samples, and exported **`10,714`** clean samples into `dataset/exports/` (`7,499` train / `1,607` val / `1,608` test, `seed = 42`).

> **Methodological Boundary:** No CNN or automatic classifier was used to predict or overwrite labels. Automated rules filtered structural/empty defects while human review handled semantic label errors.

---

## Part 1 — Data Collection & Raw Storage

1. **Prompt Assignment (`GET /api/digits/next`):** `BalancedDigitSelector` (`backend/app/services/digit_selector.py`) selects from the least-represented digit classes (`0–9`) in Neon PostgreSQL. Expected labels come from the prompt assigned prior to drawing.
2. **Canvas Capture (`frontend/src/hooks/useDrawingCanvas.ts`):** Contributors draw with black ink (`#000000`, `16` CSS px round stroke scaled by `devicePixelRatio`) on a white (`#FFFFFF`) square canvas.
3. **Storage & Immutability:** Neon PostgreSQL (`digit_samples`) stores UUIDs, assigned labels, storage keys, dimensions, timestamps, and Stage 1 verification fields (`no` `contributor_id` or `session_id` columns exist). Original PNGs in Neon Object Storage (`us-east-2`), `storage/samples/`, and `dataset/raw/{0..9}/` remain completely untouched (`RGBA`, `414×414` to `1306×1306` depending on client screen/DPR).

---

## Part 2 — Automated Data Cleaning & Preprocessing Concepts

- **Foreground Intensity Threshold (`55`):** After compositing `RGBA` onto white, converting to grayscale, and inverting (`0` = black background, `255` = white handwriting), pixels with $I \ge 55$ are treated as ink and $I < 55$ as background. This is a standard intensity threshold chosen for anti-aliased black canvas strokes (as an alternative to automatic methods like Otsu's thresholding; OpenCV Documentation).
- **Ink Ratio Thresholds (`0.008 < Ink Ratio < 0.45`):** Empirically calibrated dataset-specific bounds rather than universal constants: `0.008` (`0.8%`, paired with `bbox_max_span_ratio >= 0.13`) rejects accidental dots and micro-points across all DPRs after visual inspection exposed residual point marks around `0.4–0.7%`; `0.45` (`45%`, plus `bg_median >= 200`) rejects blacked-out scribble canvases.
- **`12%` Bounding-Box Padding:** Adds `12%` proportional margin around the detected ink bounding box (`pad = max(2, round(max(bw, bh) * 0.12))`) to avoid clipping border strokes; this is a configurable heuristic rather than a fixed research-paper standard.
- **`28 × 28` MNIST-Compatible Normalization:** Scales the padded crop into a `20 × 20` box preserving aspect ratio (`cv2.INTER_AREA`) and centers it by intensity center of mass on a `28 × 28` black-background canvas (`float32` normalized in `[0.0, 1.0]`), following MNIST conventions (LeCun et al., 1998) for uniform dimensions and ML compatibility.

### Deterministic Quality-Control Flags (Non-CNN)

| Flag Name | Trigger Condition | Function / Action |
|---|---|---|
| `FLAG_INVALID_OR_EMPTY` | Missing/corrupted PNG, metadata mismatch, `ink_ratio < 0.008`, `bbox_max_span_ratio < 0.13`, `ink_ratio > 0.45`, or `bg_median < 200`. | Rejects sample from ML exports; preserves raw PNG in `dataset/rejected/`. |
| `FLAG_UNCERTAIN_CROPPING` | Ink touches canvas border (`x0=0`, `y0=0`, `x1=W-1`, or `y1=H-1`) or crop fails. | Flags potential edge-clipped strokes for inspection. |
| `FLAG_MULTIPLE_DIGITS` | `>= 2` substantial 8-connected components separated by `>= 3%` canvas gap. | Flags potential multi-digit drawings or widely split strokes. |
| `FLAG_INCOMPLETE_DRAWING` | Passes dot rejection (`>= 0.13` span, `>= 0.008` ink) but `bbox_max_span_ratio < 0.18` or `ink_ratio < 0.015`. | Flags unusually small or faint drawings. |
| `FLAG_AMBIGUOUS_HANDWRITING` | `ink_ratio > 0.22` or aspect ratio `> 4.5` (for `label != 1`). | Flags dense scribbles or extreme aspect ratios. |
| `FLAG_POTENTIALLY_INCORRECT_DIGIT` | `label == 1` with `bw/bh > 0.90` & `ink_ratio > 0.06`, or rejected in Stage 1/Stage 2 human verification. | Flags likely mislabeled/irrelevant samples without overwriting `original_label`. |

---

## Part 3 — Human-Assisted Verification (Two Complementary Stages)

Human-assisted verification was performed through two complementary stages:
1. **Stage 1 (Platform Users via Data Verification UI):** Community reviewers inspected `394` samples (`377` approved, `17` rejected, `10,911` pending across `14` anonymous reviewer IDs). Of the `17` rejections, `2` overlapped with automated rejections and `15` were clean drawings caught for semantic label mismatch.
2. **Stage 2 (Project Team Visual Inspection — Completed):** The project team visually inspected all `11,146` processed images in `dataset/processed/{0..9}/` and deleted **`426`** irrelevant, illegible, or mislabeled samples (`10,720` kept). Notably, the `426` deleted samples included `410` previously pending samples, `9` of the `15` Stage 1 community-rejected samples, and `7` samples that community reviewers had previously approved—demonstrating the value of second-stage team auditing. The remaining `6` Stage 1 community-rejected samples were also excluded from final ML exports (`10,714` exported).

---

## Part 4 — Final Dataset Storage & Leakage Prevention

```text
dataset/
├── raw/{0..9}/                # 11,305 unmodified original PNG copies (preserved)
├── processed/{0..9}/          # 10,720 final kept 28x28 grayscale PNGs
├── rejected/                  # 591 quarantined raw PNGs (159 auto + 426 Stage 2 + 6 Stage 1)
├── metadata/
│   ├── raw_metadata.csv       # 11,305 Neon DB records
│   ├── processed_metadata.csv # 11,305 rows (QC flags, Stage 1 & 2 status, split)
│   ├── cleaning_report.csv    # 895 rows (all rejected and/or QC-flagged samples)
│   └── pipeline_summary.json  # Complete audit counts
└── exports/
    ├── images.npy             # float32 (10714, 28, 28), [0.0, 1.0]
    ├── labels.npy             # int64 (10714,), 0..9
    └── dataset.npz            # X_train, y_train, X_val, y_val, X_test, y_test, *_ids
```

- **Data Leakage Prevention:** `split.py` automatically invokes `GroupShuffleSplit` if `contributor_id` or `session_id` exists. Because `digit_samples` stores neither contributor nor session IDs (`contributor_ids_available = false`), exact SHA-256 duplicates (`4`) were removed prior to splitting and reproducible `StratifiedShuffleSplit` (`seed = 42`, `70% / 15% / 15%`) was applied (`leakage_prevention_mode = "stratified_image_level_no_contributor_id"`).

---

## Part 5 — Final Statistical Audit

### Overall Metrics

| Metric | Final Actual Count |
|---|---:|
| Total collected samples (`digit_samples`) | **11,305** |
| Raw PNG files staged (`missing_raw_files = 0`) | **11,305** |
| Automated validation & cropping — passed | **11,146** |
| Automated validation — rejected (`152` dots/points, `4` SHA-256 duplicates, `3` overfilled/dark, `0` corrupted) | **159** |
| Stage 1 community verification — approved / rejected / pending | **377 / 17 / 10,911** |
| Stage 2 team visual inspection — kept / deleted | **10,720 / 426** |
| Remaining Stage 1 community rejections excluded from export | **6** |
| Total quarantined in `dataset/rejected/` | **591** |
| Final ML-exported eligible samples (`images.npy`, `labels.npy`) | **10,714** |
| — Training set (`70%`, `seed = 42`) | **7,499** |
| — Validation set (`15%`, `seed = 42`) | **1,607** |
| — Testing set (`15%`, `seed = 42`) | **1,608** |

### Final Class Distribution (`0–9`)

| Digit | Collected | Auto Rejected | Stage 2 Deleted | Stage 2 Kept | Stage 1 Approved | Stage 1 Rejected | Train | Val | Test |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1,131 | 18 | 41 | 1,072 | 35 | 1 | 750 | 161 | 161 |
| 1 | 1,131 | 15 | 37 | 1,079 | 31 | 1 | 754 | 162 | 162 |
| 2 | 1,130 | 17 | 40 | 1,073 | 36 | 1 | 751 | 161 | 161 |
| 3 | 1,131 | 16 | 37 | 1,078 | 34 | 0 | 755 | 161 | 162 |
| 4 | 1,130 | 15 | 34 | 1,081 | 43 | 1 | 756 | 162 | 162 |
| 5 | 1,130 | 17 | 40 | 1,073 | 33 | 2 | 751 | 161 | 161 |
| 6 | 1,131 | 14 | 43 | 1,074 | 40 | 1 | 752 | 161 | 161 |
| 7 | 1,130 | 16 | 55 | 1,059 | 44 | 1 | 741 | 159 | 159 |
| 8 | 1,131 | 15 | 56 | 1,060 | 37 | 2 | 742 | 159 | 159 |
| 9 | 1,130 | 16 | 43 | 1,071 | 44 | 7 | 747 | 160 | 160 |
| **Total** | **11,305** | **159** | **426** | **10,720** | **377** | **17** | **7,499** | **1,607** | **1,608** |

---

## Part 6 — Strengths (Positive Points) & Limitations

### Positive Points
1. **High Scale & Near-Perfect Class Balance:** `11,305` real human-drawn samples collected across balanced classes (`1,059–1,081` kept per digit; `741–756` per digit in training).
2. **Complete Raw Data Preservation & Traceability:** All `11,305` unmodified high-resolution PNGs remain preserved in Neon Object Storage and `dataset/raw/{0..9}/`, while all `591` rejected images are quarantined in `dataset/rejected/` and logged in `cleaning_report.csv` rather than silently deleted.
3. **Empirically Calibrated, Reproducible Pipeline:** Scale-invariant thresholds (`0.008 < ink_ratio < 0.45`, `bbox_span >= 0.13`), aspect-ratio-preserving `cv2.INTER_AREA` downsampling, MNIST-aligned `28×28` center-of-mass normalization, and deterministic splitting (`seed = 42`) ensure 100% reproducibility without CNN label tampering.
4. **Effective Two-Stage Human QC:** Automated filtering removed `159` technical/dot/duplicate defects, while Stage 1 + Stage 2 visual review removed `432` additional semantic/mislabeled/illegible samples (`426` team deletions + `6` community rejections) — catching errors no pixel heuristic alone could detect (including `7` community false-approvals).

### Limitations
1. **No Contributor or Collection Session Identifiers (Leakage Risk):** Because `digit_samples` does not store `contributor_id` or collection `session_id`, splitting uses stratified image-level sampling rather than contributor-disjoint grouping. If contributors submitted multiple digits with consistent personal handwriting traits, test accuracy may be slightly optimistic for unseen writers.
2. **Potential Edge Clipping & Multi-Stroke Sensitivity:** `313` samples had strokes touching canvas boundaries (`FLAG_UNCERTAIN_CROPPING`), and canvas drawings vary in initial stroke thickness due to differing client `devicePixelRatio` values (`414px–1306px`).
3. **Subjectivity & Non-100% Guarantee in Human Review:** While Stage 2 visually inspected all `11,146` processed images, manual thumbnail scanning of `~11k` samples can still miss subtle ambiguities (e.g., borderline `4`/`9` or `3`/`8`), and Stage 1 community verification covered only `394` of `11,305` samples (`3.49%`).
4. **Heuristic Thresholds:** Fixed parameters (`ink_intensity_threshold = 55`, `min_ink_ratio = 0.008`, `crop_padding_ratio = 0.12`) are dataset-calibrated heuristics tailored to black-on-white HTML Canvas drawings and would require recalibration for scanned paper or different brush widths.

---

## References
1. LeCun, Y., Bottou, L., Bengio, Y., & Haffner, P. (1998). *Gradient-Based Learning Applied to Document Recognition*. Proceedings of the IEEE.
2. LeCun, Y., Cortes, C., & Burges, C. *The MNIST Database of Handwritten Digits*.
3. OpenCV Documentation. *Image Thresholding and Otsu's Method*.
