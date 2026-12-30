"""Imbalanced fraud-detection evaluation metrics (never relying on accuracy alone)."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)


def compute_fraud_metrics(
    y_true: np.ndarray,
    y_scores: np.ndarray,
    *,
    threshold: float = 0.5,
) -> dict[str, Any]:
    """Compute precision, recall, F1, PR-AUC, FPR, and confusion matrix.

    Handles single-class splits gracefully (e.g., tiny smoke-test splits with 0
    positive fraud rows) by returning ``None`` for undefined ranking metrics.
    """
    y_t = np.asarray(y_true, dtype=np.int8)
    y_s = np.asarray(y_scores, dtype=np.float64)
    y_pred = (y_s >= threshold).astype(np.int8)

    tn, fp, fn, tp = confusion_matrix(y_t, y_pred, labels=[0, 1]).ravel()
    fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

    has_both_classes = len(np.unique(y_t)) == 2
    pr_auc = float(average_precision_score(y_t, y_s)) if has_both_classes else None
    roc_auc = float(roc_auc_score(y_t, y_s)) if has_both_classes else None

    return {
        "threshold": round(float(threshold), 4),
        "support_total": int(len(y_t)),
        "support_positive": int(y_t.sum()),
        "precision": round(float(precision_score(y_t, y_pred, zero_division=0)), 6),
        "recall": round(float(recall_score(y_t, y_pred, zero_division=0)), 6),
        "f1": round(float(f1_score(y_t, y_pred, zero_division=0)), 6),
        "pr_auc": round(pr_auc, 6) if pr_auc is not None else None,
        "roc_auc": round(roc_auc, 6) if roc_auc is not None else None,
        "false_positive_rate": round(fpr, 6),
        "confusion_matrix": {
            "tn": int(tn),
            "fp": int(fp),
            "fn": int(fn),
            "tp": int(tp),
        },
        "note": (
            None
            if has_both_classes
            else "Single-class split: PR-AUC and ROC-AUC are undefined."
        ),
    }


def select_best_f1_threshold(
    y_true: np.ndarray,
    y_scores: np.ndarray,
    *,
    num_steps: int = 99,
) -> float:
    """Pick the threshold maximizing F1 on the *validation* split only."""
    y_t = np.asarray(y_true, dtype=np.int8)
    if len(np.unique(y_t)) < 2:
        return 0.5

    best_thr = 0.5
    best_f1 = -1.0
    for thr in np.linspace(0.05, 0.95, num_steps):
        y_pred = (y_scores >= thr).astype(np.int8)
        score = float(f1_score(y_t, y_pred, zero_division=0))
        if score > best_f1:
            best_f1 = score
            best_thr = float(thr)
    return round(best_thr, 4)
