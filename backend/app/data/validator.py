"""Dataset validation and quarantine reporting for PaySim-schema CSV files."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_COLUMNS: tuple[str, ...] = (
    "step",
    "type",
    "amount",
    "nameOrig",
    "oldbalanceOrg",
    "newbalanceOrig",
    "nameDest",
    "oldbalanceDest",
    "newbalanceDest",
)

OPTIONAL_TARGET_COLUMN = "isFraud"
LEAKAGE_COLUMN = "isFlaggedFraud"
VALID_TX_TYPES: frozenset[str] = frozenset(
    {"CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"}
)

NUMERIC_COLUMNS: tuple[str, ...] = (
    "step",
    "amount",
    "oldbalanceOrg",
    "newbalanceOrig",
    "oldbalanceDest",
    "newbalanceDest",
)


@dataclass
class ValidationReport:
    """Structured report of invalid/quarantined rows instead of silent coercion."""

    total_rows: int = 0
    valid_rows: int = 0
    rejected_rows: int = 0
    missing_columns: list[str] = field(default_factory=list)
    dropped_leakage_columns: list[str] = field(default_factory=list)
    missing_value_rows: int = 0
    invalid_type_rows: int = 0
    non_numeric_rows: int = 0
    negative_amount_or_balance_rows: int = 0
    self_transfer_rows: int = 0
    duplicate_rows: int = 0
    balance_mismatch_count_orig: int = 0
    balance_mismatch_count_dest: int = 0
    sample_rejected_indices: list[int] = field(default_factory=list)
    has_fraud_label: bool = False
    is_synthetic_dataset: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "rejected_rows": self.rejected_rows,
            "missing_columns": self.missing_columns,
            "dropped_leakage_columns": self.dropped_leakage_columns,
            "issues": {
                "missing_value_rows": self.missing_value_rows,
                "invalid_type_rows": self.invalid_type_rows,
                "non_numeric_rows": self.non_numeric_rows,
                "negative_amount_or_balance_rows": self.negative_amount_or_balance_rows,
                "self_transfer_rows": self.self_transfer_rows,
                "duplicate_rows": self.duplicate_rows,
            },
            "warnings": {
                "balance_mismatch_count_orig": self.balance_mismatch_count_orig,
                "balance_mismatch_count_dest": self.balance_mismatch_count_dest,
            },
            "sample_rejected_indices": self.sample_rejected_indices,
            "has_fraud_label": self.has_fraud_label,
            "is_synthetic_dataset": self.is_synthetic_dataset,
        }


def validate_paysim_dataframe(
    df: pd.DataFrame,
    *,
    drop_leakage_column: bool = True,
    max_sample_indices: int = 20,
) -> tuple[pd.DataFrame, pd.DataFrame, ValidationReport]:
    """Validate a PaySim-compatible transaction DataFrame.

    Returns:
        (valid_df, rejected_df, report)

    Note:
        Balance mismatches are counted as *warnings* rather than hard rejections
        because PaySim itself contains known balance-recording artifacts on
        merchant and fraud accounts—those discrepancies are useful ML signals.
    """
    report = ValidationReport(total_rows=int(len(df)))
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        report.missing_columns = missing
        report.rejected_rows = report.total_rows
        return df.iloc[0:0].copy(), df.copy(), report

    work = df.copy()

    # Explicitly drop leakage-prone columns from downstream modeling inputs
    if drop_leakage_column and LEAKAGE_COLUMN in work.columns:
        work = work.drop(columns=[LEAKAGE_COLUMN])
        report.dropped_leakage_columns.append(LEAKAGE_COLUMN)

    report.has_fraud_label = OPTIONAL_TARGET_COLUMN in work.columns

    # Track invalid row mask (rows that must be quarantined)
    invalid_mask = pd.Series(False, index=work.index)

    # 1. Missing values in required columns
    missing_mask = work[list(REQUIRED_COLUMNS)].isna().any(axis=1)
    report.missing_value_rows = int(missing_mask.sum())
    invalid_mask |= missing_mask

    # 2. Invalid transaction type
    tx_type_norm = work["type"].astype("string").str.strip().str.upper()
    invalid_type_mask = (~missing_mask) & (~tx_type_norm.isin(VALID_TX_TYPES))
    report.invalid_type_rows = int(invalid_type_mask.sum())
    invalid_mask |= invalid_type_mask
    work["type"] = tx_type_norm

    # 3. Numeric coercion check
    non_numeric_mask = pd.Series(False, index=work.index)
    for col in NUMERIC_COLUMNS:
        coerced = pd.to_numeric(work[col], errors="coerce")
        bad_num = work[col].notna() & coerced.isna()
        non_numeric_mask |= bad_num
        work[col] = coerced
    report.non_numeric_rows = int(non_numeric_mask.sum())
    invalid_mask |= non_numeric_mask

    # 4. Negative amounts or negative balances (or non-positive amount / negative step)
    neg_mask = (
        (work["step"] < 0)
        | (work["amount"] <= 0)
        | (work["oldbalanceOrg"] < 0)
        | (work["newbalanceOrig"] < 0)
        | (work["oldbalanceDest"] < 0)
        | (work["newbalanceDest"] < 0)
    ).fillna(False)
    report.negative_amount_or_balance_rows = int(neg_mask.sum())
    invalid_mask |= neg_mask

    # 5. Self-transfers
    orig_str = work["nameOrig"].astype("string").str.strip()
    dest_str = work["nameDest"].astype("string").str.strip()
    self_mask = (~missing_mask) & (orig_str == dest_str)
    report.self_transfer_rows = int(self_mask.sum())
    invalid_mask |= self_mask
    work["nameOrig"] = orig_str
    work["nameDest"] = dest_str

    # 6. Duplicate rows across core transaction signature
    dup_subset = [
        "step",
        "type",
        "amount",
        "nameOrig",
        "nameDest",
        "oldbalanceOrg",
        "newbalanceOrig",
    ]
    dup_mask = work.duplicated(subset=dup_subset, keep="first")
    report.duplicate_rows = int(dup_mask.sum())
    invalid_mask |= dup_mask

    # Split valid vs rejected
    rejected_df = df.loc[invalid_mask].copy()
    valid_df = work.loc[~invalid_mask].copy()

    # Standardize integer step and optional label
    if not valid_df.empty:
        valid_df["step"] = valid_df["step"].astype(np.int64)
        if report.has_fraud_label:
            valid_df[OPTIONAL_TARGET_COLUMN] = (
                pd.to_numeric(valid_df[OPTIONAL_TARGET_COLUMN], errors="coerce")
                .fillna(0)
                .astype(np.int8)
            )

        # Balance mismatch warnings (kept as informative domain anomalies)
        is_cash_in = valid_df["type"] == "CASH_IN"
        expected_orig = np.where(
            is_cash_in,
            valid_df["oldbalanceOrg"] + valid_df["amount"],
            valid_df["oldbalanceOrg"] - valid_df["amount"],
        )
        expected_dest = np.where(
            is_cash_in,
            valid_df["oldbalanceDest"] - valid_df["amount"],
            valid_df["oldbalanceDest"] + valid_df["amount"],
        )
        report.balance_mismatch_count_orig = int(
            (np.abs(expected_orig - valid_df["newbalanceOrig"]) > 1.0).sum()
        )
        report.balance_mismatch_count_dest = int(
            (np.abs(expected_dest - valid_df["newbalanceDest"]) > 1.0).sum()
        )

    report.valid_rows = int(len(valid_df))
    report.rejected_rows = int(len(rejected_df))
    report.sample_rejected_indices = [
        int(idx) for idx in rejected_df.index[:max_sample_indices]
    ]

    return valid_df, rejected_df, report
