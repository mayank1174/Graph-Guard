"""Model loading, scoring, and lightweight local attribution helper."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

try:
    import shap

    HAS_SHAP = True
except ImportError:  # pragma: no cover - optional dependency
    shap = None
    HAS_SHAP = False


class MLModelPredictor:
    """Loads a persisted Phase 3 model run and produces scores + top attributions."""

    def __init__(self, run_dir: Path, model_name: str | None = None) -> None:
        self.run_dir = Path(run_dir)
        self.manifest = json.loads((self.run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.feature_columns: list[str] = self.manifest["feature_columns"]
        self.model_name = model_name or self.manifest["best_model_by_val_pr_auc"]
        self.model_meta: dict[str, Any] = self.manifest["models"][self.model_name]
        self.uses_scaled: bool = bool(self.model_meta.get("uses_scaled_input", False))
        self.threshold: float = float(self.model_meta.get("selected_threshold", 0.5))

        self.scaler = joblib.load(self.run_dir / "scaler.joblib")
        loaded = joblib.load(self.run_dir / f"{self.model_name}.joblib")
        if self.model_name == "isolation_forest":
            self.model = loaded["model"]
            self._iso_min = float(loaded["ref_min"])
            self._iso_max = float(loaded["ref_max"])
        else:
            self.model = loaded
            self._iso_min = 0.0
            self._iso_max = 1.0

    def _prepare(self, df: pd.DataFrame) -> np.ndarray:
        X = (
            df[self.feature_columns]
            .replace([np.inf, -np.inf], np.nan)
            .fillna(0.0)
            .to_numpy(dtype=np.float64)
        )
        return self.scaler.transform(X) if self.uses_scaled else X

    def predict_scores(self, df: pd.DataFrame) -> np.ndarray:
        """Return normalized anomaly/fraud scores in [0, 1] (not calibrated probs)."""
        X = self._prepare(df)
        if self.model_name == "isolation_forest":
            raw = self.model.decision_function(X)
            denom = (self._iso_max - self._iso_min) or 1.0
            return np.clip((self._iso_max - raw) / denom, 0.0, 1.0)
        return self.model.predict_proba(X)[:, 1]

    def explain_row(self, row_df: pd.DataFrame, *, top_k: int = 5) -> list[dict[str, Any]]:
        """Return top-k feature contributors for a single transaction row."""
        X = self._prepare(row_df.iloc[[0]])

        if HAS_SHAP and shap is not None and self.model_name in ("random_forest", "xgboost"):
            explainer = shap.TreeExplainer(self.model)
            sv = explainer.shap_values(X)
            vals = sv[1][0] if isinstance(sv, list) else sv[0]
            method = "shap"
        elif hasattr(self.model, "coef_"):
            vals = (self.model.coef_[0] * X[0]).astype(np.float64)
            method = "linear_contribution"
        elif hasattr(self.model, "feature_importances_"):
            vals = self.model.feature_importances_.astype(np.float64)
            method = "global_feature_importance"
        else:
            return []

        order = np.argsort(np.abs(vals))[::-1][:top_k]
        return [
            {
                "feature": self.feature_columns[int(i)],
                "contribution": round(float(vals[int(i)]), 6),
                "method": method,
            }
            for i in order
        ]
