from pathlib import Path
import sys

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.features import (
    FEATURE_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
    build_feature_matrix,
    temporal_train_val_test_split,
)
from app.ml.prepare_features import run_feature_preparation


def _make_sequence_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "step": 1,
                "type": "TRANSFER",
                "amount": 100.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 500.0,
                "newbalanceOrig": 400.0,
                "nameDest": "C2",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 100.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
            {
                "step": 4,
                "type": "TRANSFER",
                "amount": 300.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 400.0,
                "newbalanceOrig": 100.0,
                "nameDest": "C3",
                "oldbalanceDest": 50.0,
                "newbalanceDest": 350.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
            {
                "step": 10,
                "type": "CASH_OUT",
                "amount": 100.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 100.0,
                "newbalanceOrig": 0.0,
                "nameDest": "C2",
                "oldbalanceDest": 100.0,
                "newbalanceDest": 200.0,
                "isFraud": 1,
                "isFlaggedFraud": 0,
            },
            {
                "step": 30,
                "type": "PAYMENT",
                "amount": 50.0,
                "nameOrig": "C2",
                "oldbalanceOrg": 200.0,
                "newbalanceOrig": 150.0,
                "nameDest": "M1",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 0.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
        ]
    )


def test_no_forbidden_leakage_columns_in_features():
    df = _make_sequence_df()
    featured, cols = build_feature_matrix(df)
    assert set(cols).isdisjoint(FORBIDDEN_FEATURE_COLUMNS)
    assert "isFlaggedFraud" not in featured.columns
    assert set(cols) == set(FEATURE_COLUMNS)


def test_temporal_features_are_strictly_causal_no_future_leakage():
    base = _make_sequence_df()
    base_past = base.loc[base["step"] <= 10].copy()

    # Append extreme future rows that touch the same accounts
    future = pd.DataFrame(
        [
            {
                "step": 100,
                "type": "TRANSFER",
                "amount": 999999.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 999999.0,
                "newbalanceOrig": 0.0,
                "nameDest": "C99",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 999999.0,
                "isFraud": 1,
                "isFlaggedFraud": 1,
            },
            {
                "step": 105,
                "type": "CASH_OUT",
                "amount": 500000.0,
                "nameOrig": "C2",
                "oldbalanceOrg": 500000.0,
                "newbalanceOrig": 0.0,
                "nameDest": "C1",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 500000.0,
                "isFraud": 1,
                "isFlaggedFraud": 0,
            },
        ]
    )
    extended = pd.concat([base, future], ignore_index=True)

    f_past, cols = build_feature_matrix(base_past)
    f_ext, _ = build_feature_matrix(extended)
    f_ext_past = f_ext.loc[f_ext["step"] <= 10].reset_index(drop=True)

    pd.testing.assert_frame_equal(
        f_past[cols].reset_index(drop=True),
        f_ext_past[cols],
        check_dtype=False,
    )


def test_rolling_account_counts_and_windows_exact_values():
    featured, _ = build_feature_matrix(_make_sequence_df())

    # Row 0 (C1, step 1): first tx ever
    assert featured.loc[0, "orig_prev_tx_count"] == 0
    assert featured.loc[0, "orig_tx_count_last_6h"] == 0
    assert featured.loc[0, "orig_time_since_prev_tx"] == -1.0

    # Row 1 (C1, step 4): 1 prior tx at step 1 (within 6h and 24h)
    assert featured.loc[1, "orig_prev_tx_count"] == 1
    assert featured.loc[1, "orig_prev_out_sum"] == 100.0
    assert featured.loc[1, "orig_tx_count_last_6h"] == 1
    assert featured.loc[1, "orig_tx_count_last_24h"] == 1
    assert featured.loc[1, "orig_time_since_prev_tx"] == 3.0
    assert featured.loc[1, "orig_unique_recipients_so_far"] == 1

    # Row 2 (C1, step 10): prior txs at steps 1 and 4 -> 1 within 6h (step 4), 2 within 24h
    assert featured.loc[2, "orig_prev_tx_count"] == 2
    assert featured.loc[2, "orig_tx_count_last_6h"] == 1
    assert featured.loc[2, "orig_tx_count_last_24h"] == 2
    assert featured.loc[2, "orig_drained_to_zero"] == 1
    assert featured.loc[2, "dest_prev_tx_count"] == 1  # C2 received once at step 1

    # Row 3 (M1 merchant destination)
    assert featured.loc[3, "is_merchant_dest"] == 1


def test_chronological_split_has_no_step_overlap():
    df = pd.DataFrame(
        {
            "step": list(range(1, 21)),
            "amount": np.linspace(10, 200, 20),
            "isFraud": [0] * 18 + [1, 1],
        }
    )
    train_df, val_df, test_df, meta = temporal_train_val_test_split(
        df, train_frac=0.70, val_frac=0.15
    )
    assert train_df["step"].max() < val_df["step"].min()
    assert val_df["step"].max() < test_df["step"].min()
    assert meta["train_rows"] + meta["val_rows"] + meta["test_rows"] == 20


def test_prepare_features_cli_writes_splits_and_manifest(tmp_path: Path):
    in_parquet = tmp_path / "demo_clean.parquet"
    _make_sequence_df().to_parquet(in_parquet, index=False)

    out_dir = tmp_path / "features"
    manifest = run_feature_preparation(in_parquet, out_dir, train_frac=0.5, val_frac=0.25)

    assert manifest["feature_count"] == len(FEATURE_COLUMNS)
    assert (out_dir / "demo_train.parquet").exists()
    assert (out_dir / "demo_val.parquet").exists()
    assert (out_dir / "demo_test.parquet").exists()
    assert (out_dir / "demo_feature_manifest.json").exists()
