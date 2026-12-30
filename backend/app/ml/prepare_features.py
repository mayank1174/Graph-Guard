"""CLI to build leakage-free features and chronological splits from clean Parquet."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from app.ml.features import (
    FORBIDDEN_FEATURE_COLUMNS,
    build_feature_matrix,
    temporal_train_val_test_split,
)


def run_feature_preparation(
    input_parquet: Path,
    output_dir: Path,
    *,
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> dict[str, Any]:
    """Generate engineered features and chronological train/val/test Parquet splits."""
    output_dir.mkdir(parents=True, exist_ok=True)
    clean_df = pd.read_parquet(input_parquet)
    featured_df, feature_cols = build_feature_matrix(clean_df)
    train_df, val_df, test_df, split_meta = temporal_train_val_test_split(
        featured_df, train_frac=train_frac, val_frac=val_frac
    )

    stem = input_parquet.stem.replace("_clean", "")
    train_path = output_dir / f"{stem}_train.parquet"
    val_path = output_dir / f"{stem}_val.parquet"
    test_path = output_dir / f"{stem}_test.parquet"
    manifest_path = output_dir / f"{stem}_feature_manifest.json"

    train_df.to_parquet(train_path, index=False)
    val_df.to_parquet(val_path, index=False)
    test_df.to_parquet(test_path, index=False)

    manifest: dict[str, Any] = {
        "input_parquet": str(input_parquet),
        "feature_count": len(feature_cols),
        "feature_columns": feature_cols,
        "excluded_leakage_and_target_columns": sorted(FORBIDDEN_FEATURE_COLUMNS),
        "split": split_meta,
        "artifacts": {
            "train_parquet": str(train_path),
            "val_parquet": str(val_path),
            "test_parquet": str(test_path),
            "manifest_json": str(manifest_path),
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build leakage-free features and chronological train/val/test splits."
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Path to Phase 1 clean Parquet file",
    )
    parser.add_argument(
        "--output-dir",
        default=Path("data/processed/features"),
        type=Path,
        help="Directory for split Parquet files and feature manifest JSON",
    )
    parser.add_argument("--train-frac", default=0.70, type=float)
    parser.add_argument("--val-frac", default=0.15, type=float)
    args = parser.parse_args()

    manifest = run_feature_preparation(
        args.input,
        args.output_dir,
        train_frac=args.train_frac,
        val_frac=args.val_frac,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
