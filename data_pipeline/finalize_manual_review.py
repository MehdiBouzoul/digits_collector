from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from PIL import Image

from data_pipeline.config import FLAG_POTENTIALLY_INCORRECT_DIGIT, PipelineConfig, QC_FLAG_DESCRIPTIONS
from data_pipeline.split import split_and_export


def finalize_stage2_manual_review(cfg: PipelineConfig | None = None) -> dict[str, Any]:
    """Reconcile user deletions in dataset/processed/{0..9}/, quarantine raw copies, re-split, and re-export."""
    cfg = cfg or PipelineConfig()
    meta_path = cfg.metadata_dir / "processed_metadata.csv"
    if not meta_path.is_file():
        raise FileNotFoundError(f"Missing {meta_path}. Run data_pipeline.run_pipeline first.")

    df = pd.read_csv(meta_path)
    with open(cfg.metadata_dir / "pipeline_summary.json", "r", encoding="utf-8") as f:
        prev_summary = json.load(f)

    cfg.rejected_dir.mkdir(parents=True, exist_ok=True)
    normalized_arrays: dict[str, np.ndarray] = {}

    stage2_statuses: list[str] = []
    stage2_deleted_count = 0
    stage2_kept_count = 0

    for idx, row in df.iterrows():
        sample_id = str(row["sample_id"])
        proc_rel = row["processed_image_path"]
        raw_rel = str(row["raw_image_path"])
        raw_path = cfg.dataset_dir / raw_rel

        if pd.isna(proc_rel) or not str(proc_rel).strip():
            stage2_statuses.append("not_applicable_auto_rejected")
            continue

        proc_path = cfg.dataset_dir / str(proc_rel)
        if proc_path.is_file():
            stage2_statuses.append("kept")
            stage2_kept_count += 1
            arr = np.asarray(Image.open(proc_path).convert("L"), dtype=np.float32) / 255.0
            normalized_arrays[sample_id] = arr
        else:
            stage2_statuses.append("rejected_manual_review")
            stage2_deleted_count += 1

            # Quarantine unmodified raw image in dataset/rejected/ without touching dataset/raw/
            rej_dst = cfg.rejected_dir / f"{sample_id}.png"
            if raw_path.is_file() and not rej_dst.exists():
                shutil.copy2(raw_path, rej_dst)

            df.at[idx, "processed_image_path"] = None
            df.at[idx, "rejected_image_path"] = (
                str(rej_dst.relative_to(cfg.dataset_dir)) if rej_dst.exists() else None
            )
            df.at[idx, "normalized_successfully"] = False
            df.at[idx, "validation_status"] = "rejected"
            df.at[idx, "rejection_reason"] = "stage2_manual_visual_rejected"
            df.at[idx, "flagged_for_manual_inspection"] = True

            existing_flags = (
                [f for f in str(row["qc_flags"]).split(";") if f and f != "nan"]
                if pd.notna(row["qc_flags"])
                else []
            )
            if FLAG_POTENTIALLY_INCORRECT_DIGIT not in existing_flags:
                existing_flags.append(FLAG_POTENTIALLY_INCORRECT_DIGIT)
            df.at[idx, "qc_flags"] = ";".join(sorted(set(existing_flags)))

    df["stage2_manual_review_status"] = stage2_statuses

    # Re-run reproducible stratified/group split and overwrite dataset/exports/
    final_df, split_info = split_and_export(df, normalized_arrays, cfg)
    final_df.to_csv(cfg.metadata_dir / "processed_metadata.csv", index=False)

    # Rebuild cleaning_report.csv with both automated rejections/flags and Stage 2 manual rejections
    cleaning_mask = (final_df["validation_status"] == "rejected") | (
        final_df["flagged_for_manual_inspection"] == True  # noqa: E712
    )
    cleaning_cols = [
        "sample_id",
        "original_label",
        "validation_status",
        "rejection_reason",
        "human_verification_status",
        "stage2_manual_review_status",
        "qc_flags",
        "ink_ratio",
        "bbox_max_span_ratio",
        "duplicate_of_sample_id",
        "raw_image_path",
    ]
    cleaning_df = final_df.loc[cleaning_mask, cleaning_cols]
    cleaning_df.to_csv(cfg.metadata_dir / "cleaning_report.csv", index=False)

    rejection_counts = final_df["rejection_reason"].dropna().value_counts().to_dict()
    flag_counts: dict[str, int] = {flag: 0 for flag in QC_FLAG_DESCRIPTIONS}
    for flag_str in final_df["qc_flags"].dropna():
        for flag in str(flag_str).split(";"):
            if flag in flag_counts:
                flag_counts[flag] += 1

    human_counts = final_df["human_verification_status"].fillna("unknown").value_counts().to_dict()
    stage2_by_digit = (
        final_df[final_df["stage2_manual_review_status"] == "rejected_manual_review"]
        .groupby("original_label")
        .size()
        .to_dict()
    )

    summary = {
        "ingest": prev_summary["ingest"],
        "validation_and_processing": {
            "total_collected": int(len(final_df)),
            "automatically_validated_before_stage2": int(stage2_kept_count + stage2_deleted_count),
            "automatically_rejected": int(
                (final_df["stage2_manual_review_status"] == "not_applicable_auto_rejected").sum()
            ),
            "cropped_successfully": int(final_df["cropped_successfully"].sum()),
            "normalized_kept_after_stage2": int(final_df["normalized_successfully"].sum()),
            "flagged_for_manual_inspection": int(final_df["flagged_for_manual_inspection"].sum()),
            "rejection_reasons": {str(k): int(v) for k, v in rejection_counts.items()},
            "qc_flag_counts": flag_counts,
            "qc_flag_descriptions": QC_FLAG_DESCRIPTIONS,
        },
        "human_verification": {
            "stage1_community_status_counts": {str(k): int(v) for k, v in human_counts.items()},
            "stage1_distinct_anonymous_reviewers": prev_summary["human_verification"][
                "distinct_anonymous_reviewers"
            ],
            "stage1_verification_decisions_table_rows": prev_summary["human_verification"][
                "verification_decisions_table_rows"
            ],
            "stage2_manual_review_kept": int(stage2_kept_count),
            "stage2_manual_review_deleted": int(stage2_deleted_count),
            "stage2_deleted_by_digit": {str(int(k)): int(v) for k, v in stage2_by_digit.items()},
        },
        "split_and_export": split_info,
    }

    with open(cfg.metadata_dir / "pipeline_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("Stage 2 reconciliation complete. Updated summary:")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    finalize_stage2_manual_review()
