from __future__ import annotations

import json
from typing import Any

from data_pipeline.config import PipelineConfig, QC_FLAG_DESCRIPTIONS
from data_pipeline.ingest import ingest_from_neon
from data_pipeline.split import split_and_export
from data_pipeline.validate_and_process import run_validation_and_processing


def run_all(cfg: PipelineConfig | None = None) -> dict[str, Any]:
    cfg = cfg or PipelineConfig()
    cfg.dataset_dir.mkdir(parents=True, exist_ok=True)
    cfg.metadata_dir.mkdir(parents=True, exist_ok=True)

    print("[1/4] Ingesting metadata from Neon PostgreSQL and staging raw PNG copies...")
    raw_df, ingest_info = ingest_from_neon(cfg)
    print(f"      Staged {ingest_info['raw_files_staged']} / {ingest_info['total_db_rows']} raw files.")

    print("[2/4] Inspecting, validating, cropping, and normalizing images (28x28)...")
    processed_df, cleaning_df, normalized_arrays = run_validation_and_processing(raw_df, cfg)

    print("[3/4] Splitting dataset and exporting NumPy archives...")
    final_df, split_info = split_and_export(processed_df, normalized_arrays, cfg)

    print("[4/4] Writing metadata CSVs and pipeline summary JSON...")
    final_df.to_csv(cfg.metadata_dir / "processed_metadata.csv", index=False)
    cleaning_df.to_csv(cfg.metadata_dir / "cleaning_report.csv", index=False)

    rejection_counts = (
        final_df["rejection_reason"].dropna().value_counts().to_dict()
        if len(final_df)
        else {}
    )
    flag_counts: dict[str, int] = {flag: 0 for flag in QC_FLAG_DESCRIPTIONS}
    for flag_str in final_df["qc_flags"].dropna():
        for flag in str(flag_str).split(";"):
            if flag in flag_counts:
                flag_counts[flag] += 1

    human_counts = (
        final_df["human_verification_status"].fillna("unknown").value_counts().to_dict()
        if len(final_df)
        else {}
    )

    summary = {
        "ingest": ingest_info,
        "validation_and_processing": {
            "total_collected": int(len(final_df)),
            "automatically_validated": int((final_df["validation_status"] == "valid").sum()),
            "automatically_rejected": int((final_df["validation_status"] == "rejected").sum()),
            "cropped_successfully": int(final_df["cropped_successfully"].sum()),
            "normalized_successfully": int(final_df["normalized_successfully"].sum()),
            "flagged_for_manual_inspection": int(final_df["flagged_for_manual_inspection"].sum()),
            "rejection_reasons": {str(k): int(v) for k, v in rejection_counts.items()},
            "qc_flag_counts": flag_counts,
            "qc_flag_descriptions": QC_FLAG_DESCRIPTIONS,
        },
        "human_verification": {
            "status_counts": {str(k): int(v) for k, v in human_counts.items()},
            "distinct_anonymous_reviewers": int(final_df["human_verified_by"].dropna().nunique()),
            "verification_decisions_table_rows": ingest_info["verification_decisions_table_rows"],
        },
        "split_and_export": split_info,
    }

    with open(cfg.metadata_dir / "pipeline_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("Pipeline complete. Summary:")
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    run_all()
