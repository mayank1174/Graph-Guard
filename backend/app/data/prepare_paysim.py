"""CLI to validate a PaySim CSV, cache clean Parquet, and emit an EDA JSON report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from app.data.validator import OPTIONAL_TARGET_COLUMN, validate_paysim_dataframe


def build_eda_summary(valid_df: pd.DataFrame, validation_dict: dict[str, Any]) -> dict[str, Any]:
    """Compute factual exploratory statistics from a validated PaySim DataFrame."""
    summary: dict[str, Any] = {
        "dataset_notice": (
            "Synthetic mobile-money dataset (PaySim schema). "
            "Not real Indian UPI or banking data."
        ),
        "validation": validation_dict,
    }

    if valid_df.empty:
        summary["empty"] = True
        return summary

    tx_counts = {str(k): int(v) for k, v in valid_df["type"].value_counts().items()}
    unique_senders = int(valid_df["nameOrig"].nunique())
    unique_receivers = int(valid_df["nameDest"].nunique())
    unique_accounts = int(
        pd.Index(valid_df["nameOrig"]).union(pd.Index(valid_df["nameDest"])).nunique()
    )

    summary["overview"] = {
        "valid_rows": int(len(valid_df)),
        "step_min": int(valid_df["step"].min()),
        "step_max": int(valid_df["step"].max()),
        "unique_senders": unique_senders,
        "unique_receivers": unique_receivers,
        "unique_accounts_total": unique_accounts,
        "total_amount": round(float(valid_df["amount"].sum()), 2),
        "mean_amount": round(float(valid_df["amount"].mean()), 2),
        "median_amount": round(float(valid_df["amount"].median()), 2),
        "max_amount": round(float(valid_df["amount"].max()), 2),
        "transaction_type_counts": tx_counts,
    }

    if OPTIONAL_TARGET_COLUMN in valid_df.columns:
        fraud_count = int(valid_df[OPTIONAL_TARGET_COLUMN].sum())
        total = int(len(valid_df))
        fraud_by_type = {
            str(k): int(v)
            for k, v in valid_df.groupby("type")[OPTIONAL_TARGET_COLUMN].sum().items()
        }
        summary["label_distribution"] = {
            "fraud_count": fraud_count,
            "non_fraud_count": total - fraud_count,
            "fraud_rate": round(fraud_count / total, 6) if total > 0 else 0.0,
            "fraud_by_type": fraud_by_type,
        }

    return summary


def prepare_dataset(
    input_csv: Path,
    output_dir: Path,
    *,
    max_rows: int | None = None,
) -> dict[str, Any]:
    """Validate CSV, persist clean Parquet + quarantined CSV + EDA summary JSON."""
    output_dir.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(input_csv, nrows=max_rows)
    valid_df, rejected_df, report = validate_paysim_dataframe(df)

    stem = input_csv.stem
    parquet_path = output_dir / f"{stem}_clean.parquet"
    rejected_path = output_dir / f"{stem}_rejected.csv"
    summary_path = output_dir / f"{stem}_eda_summary.json"

    if not valid_df.empty:
        valid_df.to_parquet(parquet_path, index=False)
    if not rejected_df.empty:
        rejected_df.to_csv(rejected_path, index=True)

    summary = build_eda_summary(valid_df, report.to_dict())
    summary["artifacts"] = {
        "input_csv": str(input_csv),
        "clean_parquet": str(parquet_path) if not valid_df.empty else None,
        "rejected_csv": str(rejected_path) if not rejected_df.empty else None,
        "eda_summary_json": str(summary_path),
    }

    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate a PaySim CSV and generate a clean Parquet cache + EDA summary."
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to input PaySim CSV")
    parser.add_argument(
        "--output-dir",
        default=Path("data/processed"),
        type=Path,
        help="Directory to write processed Parquet and EDA JSON",
    )
    parser.add_argument(
        "--max-rows",
        default=None,
        type=int,
        help="Optional row cap for quick local testing on the full 6.3M-row PaySim file",
    )
    args = parser.parse_args()

    summary = prepare_dataset(args.input, args.output_dir, max_rows=args.max_rows)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
