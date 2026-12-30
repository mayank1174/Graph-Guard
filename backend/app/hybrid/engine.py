"""Hybrid fraud risk scoring engine combining ML (T), GNN (G), Graph (N), and Rules (B)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from app.hybrid.rules import RuleConfig, evaluate_row_rules

RISK_ORDER: dict[str, int] = {"Low Risk": 0, "Medium Risk": 1, "High Risk": 2}


@dataclass(frozen=True)
class HybridWeights:
    """Configurable weights for composite risk scoring."""

    ml: float = 0.35
    gnn: float = 0.30
    graph: float = 0.15
    rule: float = 0.20

    def normalized(self, *, include_gnn: bool = True) -> dict[str, float]:
        raw = {
            "ml": max(self.ml, 0.0),
            "gnn": max(self.gnn, 0.0) if include_gnn else 0.0,
            "graph": max(self.graph, 0.0),
            "rule": max(self.rule, 0.0),
        }
        total = sum(raw.values())
        if total <= 0.0:
            raise ValueError("At least one hybrid weight must be strictly positive.")
        return {k: v / total for k, v in raw.items()}


@dataclass(frozen=True)
class HybridThresholds:
    """Composite 0-100 risk band thresholds (not calibrated probabilities)."""

    medium: float = 40.0
    high: float = 70.0

    def categorize(self, score_0_100: float) -> str:
        if score_0_100 >= self.high:
            return "High Risk"
        if score_0_100 >= self.medium:
            return "Medium Risk"
        return "Low Risk"


class HybridRiskEngine:
    """Combines T (ML), G (GNN), N (Graph), and B (Rules) into an explainable 0-100 score."""

    def __init__(
        self,
        *,
        weights: HybridWeights | None = None,
        thresholds: HybridThresholds | None = None,
        rule_config: RuleConfig | None = None,
    ) -> None:
        self.weights = weights or HybridWeights()
        self.thresholds = thresholds or HybridThresholds()
        self.rule_config = rule_config or RuleConfig()

    def score_dataframe(
        self,
        df: pd.DataFrame,
        *,
        ml_scores: np.ndarray | None = None,
        gnn_scores: np.ndarray | None = None,
        graph_scores: np.ndarray | None = None,
    ) -> pd.DataFrame:
        """Compute hybrid risk scores and structured explanations for each transaction."""
        n = len(df)
        if n == 0:
            return df.copy()

        has_ml = ml_scores is not None
        has_gnn = gnn_scores is not None
        has_graph = graph_scores is not None or "graph_risk_score" in df.columns

        t_arr = (
            np.clip(np.asarray(ml_scores, dtype=np.float64), 0.0, 1.0)
            if has_ml
            else np.zeros(n, dtype=np.float64)
        )
        g_arr = (
            np.clip(np.asarray(gnn_scores, dtype=np.float64), 0.0, 1.0)
            if has_gnn
            else np.zeros(n, dtype=np.float64)
        )
        if graph_scores is not None:
            n_arr = np.clip(np.asarray(graph_scores, dtype=np.float64), 0.0, 1.0)
        elif "graph_risk_score" in df.columns:
            n_arr = np.clip(df["graph_risk_score"].to_numpy(dtype=np.float64), 0.0, 1.0)
        else:
            n_arr = np.zeros(n, dtype=np.float64)

        # Normalize active weights cleanly if any model signal is absent
        raw_w = self.weights.normalized(include_gnn=has_gnn)
        if not has_ml:
            raw_w["ml"] = 0.0
        if not has_graph:
            raw_w["graph"] = 0.0
        w_sum = sum(raw_w.values()) or 1.0
        w = {k: v / w_sum for k, v in raw_w.items()}

        active_methods = [
            name
            for name, flag in (
                ("ML", has_ml),
                ("GNN", has_gnn),
                ("Graph", has_graph),
                ("Rules", True),
            )
            if flag
        ]
        method_label = "Hybrid (" + "+".join(active_methods) + ")"

        b_arr = np.zeros(n, dtype=np.float64)
        explanations: list[dict[str, Any]] = []
        categories: list[str] = []
        final_scores = np.zeros(n, dtype=np.float64)

        for idx, (_, row) in enumerate(df.iterrows()):
            b_score, triggered = evaluate_row_rules(row, config=self.rule_config)
            b_arr[idx] = b_score

            composite_0_1 = (
                w["ml"] * t_arr[idx]
                + w["gnn"] * g_arr[idx]
                + w["graph"] * n_arr[idx]
                + w["rule"] * b_score
            )
            score_100 = round(float(np.clip(composite_0_1 * 100.0, 0.0, 100.0)), 2)
            final_scores[idx] = score_100
            category = self.thresholds.categorize(score_100)
            categories.append(category)

            explanations.append(
                {
                    "components": {
                        "ml_score": round(float(t_arr[idx]), 4) if has_ml else None,
                        "gnn_score": round(float(g_arr[idx]), 4) if has_gnn else None,
                        "graph_score": round(float(n_arr[idx]), 4) if has_graph else None,
                        "rule_score": round(float(b_score), 4),
                    },
                    "weights_used": {k: round(v, 4) for k, v in w.items()},
                    "triggered_rules": triggered,
                    "is_calibrated_probability": False,
                }
            )

        out = df.copy()
        out["ml_score"] = np.round(t_arr, 6)
        out["gnn_score"] = np.round(g_arr, 6)
        out["graph_score"] = np.round(n_arr, 6)
        out["rule_score"] = np.round(b_arr, 6)
        out["final_risk_score"] = final_scores
        out["risk_category"] = categories
        out["detection_method"] = method_label
        out["explanation"] = explanations
        return out


def generate_alerts(
    scored_df: pd.DataFrame,
    *,
    min_risk_category: str = "Medium Risk",
) -> list[dict[str, Any]]:
    """Extract alert records for transactions meeting or exceeding ``min_risk_category``."""
    min_rank = RISK_ORDER.get(min_risk_category, 1)
    created_at = datetime.now(timezone.utc).isoformat()
    alerts: list[dict[str, Any]] = []

    for idx, row in scored_df.iterrows():
        cat = str(row.get("risk_category", "Low Risk"))
        if RISK_ORDER.get(cat, 0) < min_rank:
            continue

        tx_id = str(row.get("transaction_id", f"TX_{idx}"))
        explanation = row.get("explanation", {})
        reasons = [r["reason"] for r in explanation.get("triggered_rules", [])]
        if not reasons:
            reasons.append(
                f"Elevated composite model score ({row['final_risk_score']:.1f}/100)."
            )

        alerts.append(
            {
                "transaction_id": tx_id,
                "sender_account": str(row.get("nameOrig", "")),
                "receiver_account": str(row.get("nameDest", "")),
                "amount": round(float(row.get("amount", 0.0)), 2),
                "risk_score": float(row["final_risk_score"]),
                "risk_category": cat,
                "detection_method": str(row.get("detection_method", "Hybrid")),
                "reasons": reasons,
                "explanation": explanation,
                "status": "OPEN",
                "created_at": created_at,
                "is_calibrated_probability": False,
            }
        )

    alerts.sort(key=lambda a: a["risk_score"], reverse=True)
    return alerts
