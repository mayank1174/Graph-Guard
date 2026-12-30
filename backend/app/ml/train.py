"""Train, evaluate, compare, and persist traditional ML fraud baselines.

Models:
- Logistic Regression (class_weight='balanced', scaled)
- Random Forest (class_weight='balanced_subsample')
- XGBoost (optional: trained if `xgboost` is installed, else cleanly skipped)
- Isolation Forest (unsupervised anomaly baseline, normalized score in [0, 1])

Note:
    Thresholds are tuned strictly on the validation split and evaluated once
    on the chronological test split. No fabricated metrics are ever emitted.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from app.data.validator import OPTIONAL_TARGET_COLUMN
from app.ml.features import FEATURE_COLUMNS, FORBIDDEN_FEATURE_COLUMNS
from app.ml.metrics import compute_fraud_metrics, select_best_f1_threshold

try:
    from xgboost import XGBClassifier

    HAS_XGBOOST = True
except ImportError:  # pragma: no cover - optional dependency
    XGBClassifier = None
    HAS_XGBOOST = False


def _prepare_xy(df: pd.DataFrame, feature_cols: list[str]) -> tuple[np.ndarray, np.ndarray]:
    overlap = set(feature_cols).intersection(FORBIDDEN_FEATURE_COLUMNS)
    if overlap:
        raise ValueError(f"Leakage columns in feature_cols: {sorted(overlap)}")
    if OPTIONAL_TARGET_COLUMN not in df.columns:
        raise ValueError(f"Target column '{OPTIONAL_TARGET_COLUMN}' missing from dataset.")

    X = df[feature_cols].replace([np.inf, -np.inf], np.nan).fillna(0.0).to_numpy(dtype=np.float64)
    y = df[OPTIONAL_TARGET_COLUMN].to_numpy(dtype=np.int8)
    return X, y


def _normalize_anomaly_scores(raw_scores: np.ndarray, ref_min: float, ref_max: float) -> np.ndarray:
    """Invert IsolationForest decision_function (lower=more anomalous) to [0, 1]."""
    denom = (ref_max - ref_min) if (ref_max - ref_min) > 1e-12 else 1.0
    norm = (ref_max - raw_scores) / denom
    return np.clip(norm, 0.0, 1.0)


def train_and_compare_baselines(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    *,
    feature_cols: list[str] | None = None,
    output_dir: Path = Path("artifacts/ml"),
    run_id: str | None = None,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train baseline models, save versioned artifacts, and return comparison JSON."""
    cols = list(feature_cols) if feature_cols is not None else list(FEATURE_COLUMNS)
    X_train, y_train = _prepare_xy(train_df, cols)
    X_val, y_val = _prepare_xy(val_df, cols)
    X_test, y_test = _prepare_xy(test_df, cols)

    if len(np.unique(y_train)) < 2:
        raise ValueError("Training split must contain both fraud and non-fraud examples.")

    run_name = run_id or datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S")
    run_dir = output_dir / run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    # Fit scaler strictly on TRAIN split
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)
    joblib.dump(scaler, run_dir / "scaler.joblib")

    models_report: dict[str, Any] = {}
    skipped_models: dict[str, str] = {}
    saved_artifacts: dict[str, str] = {"scaler": str(run_dir / "scaler.joblib")}

    # 1. Logistic Regression
    lr = LogisticRegression(
        class_weight="balanced",
        max_iter=1000,
        random_state=random_state,
    )
    lr.fit(X_train_scaled, y_train)
    lr_val_p = lr.predict_proba(X_val_scaled)[:, 1]
    lr_thr = select_best_f1_threshold(y_val, lr_val_p)
    lr_test_p = lr.predict_proba(X_test_scaled)[:, 1]
    joblib.dump(lr, run_dir / "logistic_regression.joblib")
    saved_artifacts["logistic_regression"] = str(run_dir / "logistic_regression.joblib")
    models_report["logistic_regression"] = {
        "uses_scaled_input": True,
        "selected_threshold": lr_thr,
        "val_metrics": compute_fraud_metrics(y_val, lr_val_p, threshold=lr_thr),
        "test_metrics": compute_fraud_metrics(y_test, lr_test_p, threshold=lr_thr),
    }

    # 2. Random Forest
    rf = RandomForestClassifier(
        n_estimators=200,
        max_depth=12,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        n_jobs=-1,
        random_state=random_state,
    )
    rf.fit(X_train, y_train)
    rf_val_p = rf.predict_proba(X_val)[:, 1]
    rf_thr = select_best_f1_threshold(y_val, rf_val_p)
    rf_test_p = rf.predict_proba(X_test)[:, 1]
    joblib.dump(rf, run_dir / "random_forest.joblib")
    saved_artifacts["random_forest"] = str(run_dir / "random_forest.joblib")
    models_report["random_forest"] = {
        "uses_scaled_input": False,
        "selected_threshold": rf_thr,
        "val_metrics": compute_fraud_metrics(y_val, rf_val_p, threshold=rf_thr),
        "test_metrics": compute_fraud_metrics(y_test, rf_test_p, threshold=rf_thr),
    }

    # 3. XGBoost (optional)
    if HAS_XGBOOST and XGBClassifier is not None:
        pos = int(y_train.sum())
        neg = int(len(y_train) - pos)
        spw = float(neg / pos) if pos > 0 else 1.0
        xgb = XGBClassifier(
            n_estimators=200,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            scale_pos_weight=spw,
            eval_metric="aucpr",
            random_state=random_state,
            n_jobs=-1,
        )
        xgb.fit(X_train, y_train)
        xgb_val_p = xgb.predict_proba(X_val)[:, 1]
        xgb_thr = select_best_f1_threshold(y_val, xgb_val_p)
        xgb_test_p = xgb.predict_proba(X_test)[:, 1]
        joblib.dump(xgb, run_dir / "xgboost.joblib")
        saved_artifacts["xgboost"] = str(run_dir / "xgboost.joblib")
        models_report["xgboost"] = {
            "uses_scaled_input": False,
            "selected_threshold": xgb_thr,
            "val_metrics": compute_fraud_metrics(y_val, xgb_val_p, threshold=xgb_thr),
            "test_metrics": compute_fraud_metrics(y_test, xgb_test_p, threshold=xgb_thr),
        }
    else:
        skipped_models["xgboost"] = "Optional package 'xgboost' is not installed."

    # 4. Isolation Forest (unsupervised anomaly baseline)
    contam = float(np.clip(y_train.mean(), 0.001, 0.25))
    iso = IsolationForest(
        n_estimators=150,
        contamination=contam,
        random_state=random_state,
        n_jobs=-1,
    )
    iso.fit(X_train_scaled)
    train_raw = iso.decision_function(X_train_scaled)
    ref_min, ref_max = float(train_raw.min()), float(train_raw.max())
    iso_val_s = _normalize_anomaly_scores(iso.decision_function(X_val_scaled), ref_min, ref_max)
    iso_thr = select_best_f1_threshold(y_val, iso_val_s)
    iso_test_s = _normalize_anomaly_scores(iso.decision_function(X_test_scaled), ref_min, ref_max)
    iso_bundle = {"model": iso, "ref_min": ref_min, "ref_max": ref_max}
    joblib.dump(iso_bundle, run_dir / "isolation_forest.joblib")
    saved_artifacts["isolation_forest"] = str(run_dir / "isolation_forest.joblib")
    models_report["isolation_forest"] = {
        "uses_scaled_input": True,
        "unsupervised": True,
        "selected_threshold": iso_thr,
        "val_metrics": compute_fraud_metrics(y_val, iso_val_s, threshold=iso_thr),
        "test_metrics": compute_fraud_metrics(y_test, iso_test_s, threshold=iso_thr),
    }

    # Rank supervised models by validation PR-AUC (fallback to F1 if undefined)
    supervised = [m for m in ("xgboost", "random_forest", "logistic_regression") if m in models_report]
    best_model_name = max(
        supervised,
        key=lambda m: (
            models_report[m]["val_metrics"]["pr_auc"]
            if models_report[m]["val_metrics"]["pr_auc"] is not None
            else -1.0,
            models_report[m]["val_metrics"]["f1"],
        ),
    )

    manifest: dict[str, Any] = {
        "run_id": run_name,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "primary_metric": "pr_auc",
        "disclaimer": (
            "Metrics reflect the provided splits only. Raw scores are not calibrated "
            "probabilities unless explicitly calibrated on a held-out split."
        ),
        "feature_count": len(cols),
        "feature_columns": cols,
        "best_model_by_val_pr_auc": best_model_name,
        "models": models_report,
        "skipped_models": skipped_models,
        "artifacts": saved_artifacts,
    }

    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and compare Phase 3 ML baselines.")
    parser.add_argument("--train", required=True, type=Path)
    parser.add_argument("--val", required=True, type=Path)
    parser.add_argument("--test", required=True, type=Path)
    parser.add_argument("--output-dir", default=Path("artifacts/ml"), type=Path)
    parser.add_argument("--run-id", default=None, type=str)
    args = parser.parse_args()

    manifest = train_and_compare_baselines(
        pd.read_parquet(args.train),
        pd.read_parquet(args.val),
        pd.read_parquet(args.test),
        output_dir=args.output_dir,
        run_id=args.run_id,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
