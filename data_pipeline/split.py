from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, StratifiedShuffleSplit

from data_pipeline.config import PipelineConfig


def split_and_export(
    processed_df: pd.DataFrame,
    normalized_arrays: dict[str, np.ndarray],
    cfg: PipelineConfig,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Split clean samples reproducibly (group-aware when contributor/session IDs exist) and export NumPy arrays."""
    cfg.exports_dir.mkdir(parents=True, exist_ok=True)

    df = processed_df.copy()
    eligible_mask = (
        (df["validation_status"] == "valid")
        & (df["normalized_successfully"] == True)  # noqa: E712
        & (df["human_verification_status"] != "rejected")
    )
    eligible_idx = df.index[eligible_mask].to_numpy()
    df["split"] = "excluded"

    if len(eligible_idx) == 0:
        raise RuntimeError("No eligible processed samples available for dataset splitting.")

    eligible_df = df.loc[eligible_idx]
    has_contributors = eligible_df["contributor_id"].notna().all() and (
        eligible_df["contributor_id"].astype(str).str.strip() != ""
    ).all()
    has_sessions = eligible_df["session_id"].notna().all() and (
        eligible_df["session_id"].astype(str).str.strip() != ""
    ).all()

    val_test_ratio = cfg.val_ratio + cfg.test_ratio
    test_share_of_temp = cfg.test_ratio / val_test_ratio

    if has_contributors or has_sessions:
        group_col = "contributor_id" if has_contributors else "session_id"
        groups = eligible_df[group_col].astype(str).to_numpy()
        leakage_mode = f"group_shuffle_by_{group_col}"
        splitter_1 = GroupShuffleSplit(
            n_splits=1,
            test_size=val_test_ratio,
            random_state=cfg.random_seed,
        )
        train_rel, temp_rel = next(splitter_1.split(eligible_idx, eligible_df["original_label"], groups))

        temp_idx = eligible_idx[temp_rel]
        temp_groups = df.loc[temp_idx, group_col].astype(str).to_numpy()
        splitter_2 = GroupShuffleSplit(
            n_splits=1,
            test_size=test_share_of_temp,
            random_state=cfg.random_seed,
        )
        val_rel, test_rel = next(
            splitter_2.split(temp_idx, df.loc[temp_idx, "original_label"], temp_groups)
        )
        train_idx = eligible_idx[train_rel]
        val_idx = temp_idx[val_rel]
        test_idx = temp_idx[test_rel]
    else:
        leakage_mode = "stratified_image_level_no_contributor_id"
        labels = eligible_df["original_label"].astype(int).to_numpy()
        splitter_1 = StratifiedShuffleSplit(
            n_splits=1,
            test_size=val_test_ratio,
            random_state=cfg.random_seed,
        )
        train_rel, temp_rel = next(splitter_1.split(eligible_idx, labels))

        temp_idx = eligible_idx[temp_rel]
        temp_labels = df.loc[temp_idx, "original_label"].astype(int).to_numpy()
        splitter_2 = StratifiedShuffleSplit(
            n_splits=1,
            test_size=test_share_of_temp,
            random_state=cfg.random_seed,
        )
        val_rel, test_rel = next(splitter_2.split(temp_idx, temp_labels))
        train_idx = eligible_idx[train_rel]
        val_idx = temp_idx[val_rel]
        test_idx = temp_idx[test_rel]

    df.loc[train_idx, "split"] = "train"
    df.loc[val_idx, "split"] = "val"
    df.loc[test_idx, "split"] = "test"

    def _gather(indices: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        ids = df.loc[indices, "sample_id"].astype(str).to_numpy(dtype="U64")
        imgs = np.stack([normalized_arrays[sid] for sid in ids]).astype(np.float32)
        lbls = df.loc[indices, "original_label"].astype(np.int64).to_numpy()
        return imgs, lbls, ids

    X_all, y_all, _ = _gather(eligible_idx)
    X_train, y_train, train_ids = _gather(train_idx)
    X_val, y_val, val_ids = _gather(val_idx)
    X_test, y_test, test_ids = _gather(test_idx)

    np.save(cfg.exports_dir / "images.npy", X_all)
    np.save(cfg.exports_dir / "labels.npy", y_all)
    np.savez_compressed(
        cfg.exports_dir / "dataset.npz",
        X_train=X_train,
        y_train=y_train,
        X_val=X_val,
        y_val=y_val,
        X_test=X_test,
        y_test=y_test,
        train_ids=train_ids,
        val_ids=val_ids,
        test_ids=test_ids,
    )

    split_info = {
        "leakage_prevention_mode": leakage_mode,
        "contributor_ids_available": bool(has_contributors),
        "session_ids_available": bool(has_sessions),
        "random_seed": cfg.random_seed,
        "eligible_export_samples": int(len(eligible_idx)),
        "train_count": int(len(train_idx)),
        "val_count": int(len(val_idx)),
        "test_count": int(len(test_idx)),
        "excluded_count": int((~eligible_mask).sum()),
        "image_shape": list(X_all.shape),
        "image_dtype": str(X_all.dtype),
        "pixel_min": float(X_all.min()),
        "pixel_max": float(X_all.max()),
    }
    return df, split_info
