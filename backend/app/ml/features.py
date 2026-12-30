"""Leakage-free transaction and temporal account feature engineering for PaySim."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

import numpy as np
import pandas as pd

from app.data.validator import LEAKAGE_COLUMN, OPTIONAL_TARGET_COLUMN

TX_TYPES: tuple[str, ...] = ("CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER")

TRANSACTION_FEATURE_COLUMNS: tuple[str, ...] = (
    "log1p_amount",
    "hour_of_day",
    "day_index",
    "type_CASH_IN",
    "type_CASH_OUT",
    "type_DEBIT",
    "type_PAYMENT",
    "type_TRANSFER",
    "orig_balance_delta",
    "dest_balance_delta",
    "orig_balance_error",
    "dest_balance_error",
    "orig_drained_to_zero",
    "dest_was_zero",
    "amount_to_orig_balance_ratio",
    "is_merchant_dest",
)

TEMPORAL_ACCOUNT_FEATURE_COLUMNS: tuple[str, ...] = (
    "orig_prev_tx_count",
    "orig_prev_out_sum",
    "orig_prev_out_mean",
    "orig_time_since_prev_tx",
    "orig_amount_vs_mean_ratio",
    "orig_unique_recipients_so_far",
    "orig_tx_count_last_6h",
    "orig_tx_count_last_24h",
    "dest_prev_tx_count",
    "dest_prev_in_sum",
    "dest_prev_in_mean",
    "dest_unique_senders_so_far",
)

FEATURE_COLUMNS: tuple[str, ...] = (
    TRANSACTION_FEATURE_COLUMNS + TEMPORAL_ACCOUNT_FEATURE_COLUMNS
)

FORBIDDEN_FEATURE_COLUMNS: frozenset[str] = frozenset(
    {OPTIONAL_TARGET_COLUMN, LEAKAGE_COLUMN}
)


def build_transaction_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly row-level features without cross-row or target leakage."""
    out = df.copy()
    if LEAKAGE_COLUMN in out.columns:
        out = out.drop(columns=[LEAKAGE_COLUMN])

    amount = out["amount"].astype(np.float64)
    old_orig = out["oldbalanceOrg"].astype(np.float64)
    new_orig = out["newbalanceOrig"].astype(np.float64)
    old_dest = out["oldbalanceDest"].astype(np.float64)
    new_dest = out["newbalanceDest"].astype(np.float64)
    step = out["step"].astype(np.int64)

    out["log1p_amount"] = np.log1p(np.maximum(amount, 0.0))
    out["hour_of_day"] = (step % 24).astype(np.int8)
    out["day_index"] = (step // 24).astype(np.int32)

    tx_type = out["type"].astype("string").str.upper()
    for t in TX_TYPES:
        out[f"type_{t}"] = (tx_type == t).astype(np.int8)

    is_cash_in = tx_type == "CASH_IN"
    out["orig_balance_delta"] = new_orig - old_orig
    out["dest_balance_delta"] = new_dest - old_dest

    expected_orig = np.where(is_cash_in, old_orig + amount, old_orig - amount)
    expected_dest = np.where(is_cash_in, old_dest - amount, old_dest + amount)
    out["orig_balance_error"] = expected_orig - new_orig
    out["dest_balance_error"] = expected_dest - new_dest

    out["orig_drained_to_zero"] = ((old_orig > 0.0) & (new_orig == 0.0)).astype(np.int8)
    out["dest_was_zero"] = (old_dest == 0.0).astype(np.int8)
    out["amount_to_orig_balance_ratio"] = np.where(
        old_orig > 0.0, np.clip(amount / (old_orig + 1e-6), 0.0, 100.0), 0.0
    )
    out["is_merchant_dest"] = (
        out["nameDest"].astype("string").str.startswith("M").fillna(False).astype(np.int8)
    )
    return out


def build_temporal_account_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal account-level features using only past transactions.

    Rows are processed in ascending chronological order of `step` (preserving
    original relative order for ties). For every row at step `t`, ONLY
    transactions strictly preceding it in the sequence are included in its
    historical aggregates.
    """
    out = df.copy()
    n = len(out)
    if n == 0:
        for col in TEMPORAL_ACCOUNT_FEATURE_COLUMNS:
            out[col] = pd.Series(dtype=np.float64)
        return out

    # Track original position to restore caller order cleanly
    out["_orig_pos"] = np.arange(n)
    ordered = out.sort_values(["step", "_orig_pos"], kind="mergesort").reset_index(drop=True)

    steps = ordered["step"].to_numpy(dtype=np.int64)
    amounts = ordered["amount"].to_numpy(dtype=np.float64)
    origs = ordered["nameOrig"].astype(str).to_numpy()
    dests = ordered["nameDest"].astype(str).to_numpy()

    orig_prev_count = np.zeros(n, dtype=np.int32)
    orig_prev_sum = np.zeros(n, dtype=np.float64)
    orig_prev_mean = np.zeros(n, dtype=np.float64)
    orig_time_since = np.full(n, -1.0, dtype=np.float64)
    orig_amt_ratio = np.ones(n, dtype=np.float64)
    orig_uniq_recip = np.zeros(n, dtype=np.int32)
    orig_cnt_6h = np.zeros(n, dtype=np.int32)
    orig_cnt_24h = np.zeros(n, dtype=np.int32)

    dest_prev_count = np.zeros(n, dtype=np.int32)
    dest_prev_sum = np.zeros(n, dtype=np.float64)
    dest_prev_mean = np.zeros(n, dtype=np.float64)
    dest_uniq_senders = np.zeros(n, dtype=np.int32)

    # Sender state
    s_count: dict[str, int] = defaultdict(int)
    s_sum: dict[str, float] = defaultdict(float)
    s_last_step: dict[str, int] = {}
    s_recips: dict[str, set[str]] = defaultdict(set)
    s_win_6h: dict[str, deque[int]] = defaultdict(deque)
    s_win_24h: dict[str, deque[int]] = defaultdict(deque)

    # Receiver state
    d_count: dict[str, int] = defaultdict(int)
    d_sum: dict[str, float] = defaultdict(float)
    d_senders: dict[str, set[str]] = defaultdict(set)

    for i in range(n):
        t = int(steps[i])
        amt = float(amounts[i])
        u = origs[i]
        v = dests[i]

        # Read PRIOR sender stats before updating with current row
        uc = s_count[u]
        us = s_sum[u]
        um = (us / uc) if uc > 0 else 0.0
        orig_prev_count[i] = uc
        orig_prev_sum[i] = us
        orig_prev_mean[i] = um
        if u in s_last_step:
            orig_time_since[i] = float(t - s_last_step[u])
        if um > 0.0:
            orig_amt_ratio[i] = min(amt / (um + 1e-6), 100.0)
        orig_uniq_recip[i] = len(s_recips[u])

        q6 = s_win_6h[u]
        while q6 and (t - q6[0]) > 6:
            q6.popleft()
        orig_cnt_6h[i] = len(q6)

        q24 = s_win_24h[u]
        while q24 and (t - q24[0]) > 24:
            q24.popleft()
        orig_cnt_24h[i] = len(q24)

        # Read PRIOR receiver stats before updating with current row
        vc = d_count[v]
        vs = d_sum[v]
        dest_prev_count[i] = vc
        dest_prev_sum[i] = vs
        dest_prev_mean[i] = (vs / vc) if vc > 0 else 0.0
        dest_uniq_senders[i] = len(d_senders[v])

        # Update state with current transaction for future rows
        s_count[u] = uc + 1
        s_sum[u] = us + amt
        s_last_step[u] = t
        s_recips[u].add(v)
        q6.append(t)
        q24.append(t)

        d_count[v] = vc + 1
        d_sum[v] = vs + amt
        d_senders[v].add(u)

    ordered["orig_prev_tx_count"] = orig_prev_count
    ordered["orig_prev_out_sum"] = orig_prev_sum
    ordered["orig_prev_out_mean"] = orig_prev_mean
    ordered["orig_time_since_prev_tx"] = orig_time_since
    ordered["orig_amount_vs_mean_ratio"] = orig_amt_ratio
    ordered["orig_unique_recipients_so_far"] = orig_uniq_recip
    ordered["orig_tx_count_last_6h"] = orig_cnt_6h
    ordered["orig_tx_count_last_24h"] = orig_cnt_24h
    ordered["dest_prev_tx_count"] = dest_prev_count
    ordered["dest_prev_in_sum"] = dest_prev_sum
    ordered["dest_prev_in_mean"] = dest_prev_mean
    ordered["dest_unique_senders_so_far"] = dest_uniq_senders

    restored = ordered.sort_values("_orig_pos", kind="mergesort").drop(columns=["_orig_pos"])
    restored.index = df.index
    return restored


def build_feature_matrix(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Run full leakage-free feature engineering and return (featured_df, feature_cols)."""
    tx_df = build_transaction_features(df)
    full_df = build_temporal_account_features(tx_df)

    feature_cols = list(FEATURE_COLUMNS)
    overlap = set(feature_cols).intersection(FORBIDDEN_FEATURE_COLUMNS)
    if overlap:
        raise ValueError(f"Leakage columns detected in feature list: {sorted(overlap)}")

    return full_df, feature_cols


def temporal_train_val_test_split(
    df: pd.DataFrame,
    *,
    train_frac: float = 0.70,
    val_frac: float = 0.15,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Split DataFrame chronologically by `step` to prevent future-data leakage."""
    if not (0.0 < train_frac < 1.0 and 0.0 < val_frac < 1.0 and train_frac + val_frac < 1.0):
        raise ValueError("train_frac and val_frac must be in (0, 1) and sum to < 1.")

    ordered = df.sort_values("step", kind="mergesort")
    n = len(ordered)
    if n == 0:
        empty = ordered.copy()
        return empty, empty, empty, {"train_rows": 0, "val_rows": 0, "test_rows": 0}

    train_cut_step = int(ordered["step"].iloc[int(n * train_frac) - 1])
    val_cut_step = int(ordered["step"].iloc[int(n * (train_frac + val_frac)) - 1])

    train_df = ordered.loc[ordered["step"] <= train_cut_step].copy()
    val_df = ordered.loc[
        (ordered["step"] > train_cut_step) & (ordered["step"] <= val_cut_step)
    ].copy()
    test_df = ordered.loc[ordered["step"] > val_cut_step].copy()

    # Fallback if a dataset has too few distinct steps to form non-empty splits
    if val_df.empty or test_df.empty:
        i1 = max(1, int(n * train_frac))
        i2 = max(i1 + 1, int(n * (train_frac + val_frac)))
        train_df = ordered.iloc[:i1].copy()
        val_df = ordered.iloc[i1:i2].copy()
        test_df = ordered.iloc[i2:].copy()

    meta: dict[str, Any] = {
        "split_strategy": "chronological_by_step",
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "test_rows": int(len(test_df)),
        "train_step_range": [int(train_df["step"].min()), int(train_df["step"].max())]
        if not train_df.empty
        else None,
        "val_step_range": [int(val_df["step"].min()), int(val_df["step"].max())]
        if not val_df.empty
        else None,
        "test_step_range": [int(test_df["step"].min()), int(test_df["step"].max())]
        if not test_df.empty
        else None,
    }
    if OPTIONAL_TARGET_COLUMN in ordered.columns:
        meta["fraud_counts"] = {
            "train": int(train_df[OPTIONAL_TARGET_COLUMN].sum()) if not train_df.empty else 0,
            "val": int(val_df[OPTIONAL_TARGET_COLUMN].sum()) if not val_df.empty else 0,
            "test": int(test_df[OPTIONAL_TARGET_COLUMN].sum()) if not test_df.empty else 0,
        }
    return train_df, val_df, test_df, meta
