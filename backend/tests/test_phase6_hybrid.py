from pathlib import Path
import sys

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.hybrid.engine import (
    HybridRiskEngine,
    HybridThresholds,
    HybridWeights,
    generate_alerts,
)
from app.hybrid.rules import evaluate_row_rules


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            # Suspicious: full drain + balance mismatch + cycle + high velocity
            {
                "transaction_id": "TX_HIGH",
                "type": "TRANSFER",
                "amount": 250_000.0,
                "nameOrig": "C100",
                "nameDest": "C200",
                "oldbalanceOrg": 250_000.0,
                "newbalanceOrig": 0.0,
                "orig_balance_error": 150.0,
                "orig_tx_count_last_6h": 4,
                "orig_cycle_count": 2,
                "dest_cycle_count": 1,
                "orig_amount_vs_mean_ratio": 8.0,
                "graph_risk_score": 0.9,
            },
            # Benign normal payment
            {
                "transaction_id": "TX_LOW",
                "type": "PAYMENT",
                "amount": 25.0,
                "nameOrig": "C300",
                "nameDest": "M100",
                "oldbalanceOrg": 500.0,
                "newbalanceOrig": 475.0,
                "orig_balance_error": 0.0,
                "orig_tx_count_last_6h": 0,
                "orig_cycle_count": 0,
                "dest_cycle_count": 0,
                "orig_amount_vs_mean_ratio": 1.0,
                "graph_risk_score": 0.05,
            },
        ]
    )


def test_rules_trigger_expected_codes_and_clamp():
    df = _sample_df()
    high_score, high_rules = evaluate_row_rules(df.iloc[0])
    codes = {r["code"] for r in high_rules}

    assert high_score == 1.0
    assert {
        "FULL_BALANCE_DRAIN",
        "BALANCE_ERROR_ANOMALY",
        "RAPID_VELOCITY_BURST",
        "SHORT_CYCLE_RELAY",
        "HIGH_AMOUNT_OUTLIER",
    }.issubset(codes)

    low_score, low_rules = evaluate_row_rules(df.iloc[1])
    assert low_score == 0.0
    assert low_rules == []


def test_hybrid_engine_scores_and_generates_alerts():
    df = _sample_df()
    engine = HybridRiskEngine(
        weights=HybridWeights(ml=0.35, gnn=0.30, graph=0.15, rule=0.20),
        thresholds=HybridThresholds(medium=40.0, high=70.0),
    )

    scored = engine.score_dataframe(
        df,
        ml_scores=np.array([0.92, 0.03]),
        gnn_scores=np.array([0.88, 0.04]),
    )
    assert scored.loc[0, "risk_category"] == "High Risk"
    assert scored.loc[1, "risk_category"] == "Low Risk"
    assert scored.loc[0, "detection_method"] == "Hybrid (ML+GNN+Graph+Rules)"
    assert scored.loc[0, "explanation"]["is_calibrated_probability"] is False

    alerts = generate_alerts(scored, min_risk_category="Medium Risk")
    assert len(alerts) == 1
    assert alerts[0]["transaction_id"] == "TX_HIGH"
    assert alerts[0]["status"] == "OPEN"
    assert len(alerts[0]["reasons"]) >= 3


def test_hybrid_engine_graceful_fallback_without_gnn():
    df = _sample_df()
    engine = HybridRiskEngine()
    scored = engine.score_dataframe(df, ml_scores=np.array([0.85, 0.02]), gnn_scores=None)

    assert scored.loc[0, "detection_method"] == "Hybrid (ML+Graph+Rules)"
    weights = scored.loc[0, "explanation"]["weights_used"]
    assert weights["gnn"] == 0.0
    assert abs(sum(weights.values()) - 1.0) < 1e-3
