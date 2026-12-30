from pathlib import Path
import sys

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.data.prepare_paysim import prepare_dataset
from app.data.validator import LEAKAGE_COLUMN, validate_paysim_dataframe


def _sample_rows() -> pd.DataFrame:
    return pd.DataFrame(
        [
            # Valid row
            {
                "step": 1,
                "type": "TRANSFER",
                "amount": 1000.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 2000.0,
                "newbalanceOrig": 1000.0,
                "nameDest": "C2",
                "oldbalanceDest": 500.0,
                "newbalanceDest": 1500.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
            # Duplicate of row 0
            {
                "step": 1,
                "type": "TRANSFER",
                "amount": 1000.0,
                "nameOrig": "C1",
                "oldbalanceOrg": 2000.0,
                "newbalanceOrig": 1000.0,
                "nameDest": "C2",
                "oldbalanceDest": 500.0,
                "newbalanceDest": 1500.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
            # Invalid transaction type
            {
                "step": 2,
                "type": "CRYPTO",
                "amount": 50.0,
                "nameOrig": "C3",
                "oldbalanceOrg": 100.0,
                "newbalanceOrig": 50.0,
                "nameDest": "C4",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 50.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
            # Negative amount
            {
                "step": 3,
                "type": "PAYMENT",
                "amount": -25.0,
                "nameOrig": "C5",
                "oldbalanceOrg": 100.0,
                "newbalanceOrig": 125.0,
                "nameDest": "M1",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 0.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
            # Self-transfer
            {
                "step": 4,
                "type": "TRANSFER",
                "amount": 100.0,
                "nameOrig": "C6",
                "oldbalanceOrg": 500.0,
                "newbalanceOrig": 400.0,
                "nameDest": "C6",
                "oldbalanceDest": 500.0,
                "newbalanceDest": 600.0,
                "isFraud": 0,
                "isFlaggedFraud": 0,
            },
            # Missing value
            {
                "step": 5,
                "type": "CASH_OUT",
                "amount": None,
                "nameOrig": "C7",
                "oldbalanceOrg": 500.0,
                "newbalanceOrig": 0.0,
                "nameDest": "C8",
                "oldbalanceDest": 0.0,
                "newbalanceDest": 500.0,
                "isFraud": 1,
                "isFlaggedFraud": 0,
            },
        ]
    )


def test_validator_quarantines_invalid_rows_and_drops_leakage():
    df = _sample_rows()
    valid_df, rejected_df, report = validate_paysim_dataframe(df)

    assert report.total_rows == 6
    assert report.valid_rows == 1
    assert report.rejected_rows == 5
    assert LEAKAGE_COLUMN not in valid_df.columns
    assert LEAKAGE_COLUMN in report.dropped_leakage_columns
    assert report.duplicate_rows == 1
    assert report.invalid_type_rows == 1
    assert report.negative_amount_or_balance_rows == 1
    assert report.self_transfer_rows == 1
    assert report.missing_value_rows == 1
    assert len(rejected_df) == 5


def test_validator_reports_missing_required_columns():
    df = pd.DataFrame([{"step": 1, "amount": 10.0}])
    valid_df, rejected_df, report = validate_paysim_dataframe(df)

    assert valid_df.empty
    assert len(rejected_df) == 1
    assert "nameOrig" in report.missing_columns
    assert "nameDest" in report.missing_columns


def test_prepare_dataset_writes_parquet_and_summary(tmp_path: Path):
    csv_path = tmp_path / "mini_paysim.csv"
    _sample_rows().to_csv(csv_path, index=False)

    out_dir = tmp_path / "processed"
    summary = prepare_dataset(csv_path, out_dir)

    assert summary["overview"]["valid_rows"] == 1
    assert summary["validation"]["rejected_rows"] == 5
    assert (out_dir / "mini_paysim_clean.parquet").exists()
    assert (out_dir / "mini_paysim_rejected.csv").exists()
    assert (out_dir / "mini_paysim_eda_summary.json").exists()
