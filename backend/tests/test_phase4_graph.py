from pathlib import Path
import sys

import numpy as np
import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.graph.builder import TemporalGraphBuilder, compute_account_graph_metrics
from app.graph.features import compute_graph_risk_features, extract_ego_graph_json


def _make_graph_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            # 3-hop cycle: A -> B -> C -> A (steps 1..3)
            {"step": 1, "type": "TRANSFER", "amount": 500.0, "nameOrig": "A", "nameDest": "B"},
            {"step": 2, "type": "TRANSFER", "amount": 500.0, "nameOrig": "B", "nameDest": "C"},
            {"step": 3, "type": "TRANSFER", "amount": 500.0, "nameOrig": "C", "nameDest": "A"},
            # Later edge after cutoff (step 10)
            {"step": 10, "type": "CASH_OUT", "amount": 1000.0, "nameOrig": "C", "nameDest": "Z"},
            {"step": 11, "type": "TRANSFER", "amount": 200.0, "nameOrig": "Z", "nameDest": "Y"},
            {"step": 12, "type": "PAYMENT", "amount": 50.0, "nameOrig": "Y", "nameDest": "M1"},
        ]
    )


def test_temporal_cutoff_excludes_future_edges():
    df = _make_graph_df()
    g_early = TemporalGraphBuilder.build(df, t_cutoff=3)
    assert set(g_early.nodes()) == {"A", "B", "C"}
    assert "Z" not in g_early
    assert g_early.number_of_edges() == 3

    g_full = TemporalGraphBuilder.build(df)
    assert "Z" in g_full and "M1" in g_full
    assert g_full.number_of_edges() == 6


def test_cycle_detection_and_graph_metrics():
    df = _make_graph_df()
    g = TemporalGraphBuilder.build(df)
    metrics = compute_account_graph_metrics(g)

    assert metrics["A"]["cycle_count"] >= 1
    assert metrics["B"]["cycle_count"] >= 1
    assert metrics["C"]["cycle_count"] >= 1
    assert metrics["M1"]["cycle_count"] == 0
    assert metrics["A"]["wcc_size"] == 6


def test_graph_risk_features_and_bounds():
    df = _make_graph_df()
    out_df, node_metrics = compute_graph_risk_features(df)

    scores = out_df["graph_risk_score"].to_numpy()
    assert np.all((scores >= 0.0) & (scores <= 1.0))
    # Cycle participants should score higher than leaf merchant edge
    cycle_score = out_df.loc[out_df["nameOrig"] == "A", "graph_risk_score"].iloc[0]
    leaf_score = out_df.loc[out_df["nameDest"] == "M1", "graph_risk_score"].iloc[0]
    assert cycle_score > leaf_score
    assert "structural_risk_score" in node_metrics["A"]


def test_ego_graph_json_respects_max_nodes_cap():
    df = _make_graph_df()
    g = TemporalGraphBuilder.build(df)
    payload = extract_ego_graph_json(g, "A", hops=2, max_nodes=3)

    assert payload["center_account"] == "A"
    assert payload["node_count"] == 3
    assert payload["truncated"] is True
    assert len(payload["elements"]["nodes"]) == 3
