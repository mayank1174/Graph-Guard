from pathlib import Path
import sys

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.data.generate_sample import generate_synthetic_sample
from app.data.validator import validate_paysim_dataframe
from app.ml.features import build_feature_matrix, temporal_train_val_test_split
from app.ml.metrics import compute_fraud_metrics
from app.ml.predict import MLModelPredictor
from app.ml.train import train_and_compare_baselines


def test_compute_fraud_metrics_single_class_returns_none_auc():
    y_true = np.array([0, 0, 0, 0], dtype=np.int8)
    y_scores = np.array([0.1, 0.2, 0.8, 0.05], dtype=np.float64)
    metrics = compute_fraud_metrics(y_true, y_scores, threshold=0.5)

    assert metrics["pr_auc"] is None
    assert metrics["roc_auc"] is None
    assert metrics["confusion_matrix"]["fp"] == 1
    assert metrics["false_positive_rate"] == 0.25


def test_train_persist_reload_and_explain(tmp_path: Path):
    csv_path = tmp_path / "smoke.csv"
    generate_synthetic_sample(csv_path, n_rows=400, seed=7)
    valid_df, _, _ = validate_paysim_dataframe(pd.read_csv(csv_path))
    featured_df, cols = build_feature_matrix(valid_df)
    train_df, val_df, test_df, _ = temporal_train_val_test_split(
        featured_df, train_frac=0.65, val_frac=0.15
    )

    out_dir = tmp_path / "artifacts_ml"
    manifest = train_and_compare_baselines(
        train_df,
        val_df,
        test_df,
        feature_cols=cols,
        output_dir=out_dir,
        run_id="unit_test_run",
    )

    assert "logistic_regression" in manifest["models"]
    assert "random_forest" in manifest["models"]
    assert "isolation_forest" in manifest["models"]
    assert manifest["best_model_by_val_pr_auc"] in manifest["models"]

    run_dir = out_dir / "unit_test_run"
    assert (run_dir / "manifest.json").exists()
    assert (run_dir / "scaler.joblib").exists()

    predictor = MLModelPredictor(run_dir)
    scores = predictor.predict_scores(test_df)
    assert len(scores) == len(test_df)
    assert np.all((scores >= 0.0) & (scores <= 1.0))

    reasons = predictor.explain_row(test_df.iloc[[0]], top_k=3)
    assert len(reasons) == 3
    assert all("feature" in r and "contribution" in r for r in reasons)
