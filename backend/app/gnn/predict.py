"""Inference loader for persisted Phase 5 GraphSAGE checkpoints."""

from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch

from app.gnn.data import build_graph_batch
from app.gnn.model import GraphSAGEFraudNet


class GNNFraudPredictor:
    """Loads a trained GraphSAGE run and scores transaction edges in [0, 1]."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = Path(run_dir)
        self.manifest = json.loads((self.run_dir / "manifest.json").read_text(encoding="utf-8"))
        self.edge_feature_cols: list[str] = self.manifest["edge_feature_cols"]
        self.threshold: float = float(self.manifest.get("selected_threshold", 0.5))

        hp = self.manifest["hyperparameters"]
        self.model = GraphSAGEFraudNet(
            node_in_dim=int(self.manifest["node_in_dim"]),
            edge_in_dim=int(self.manifest["edge_in_dim"]),
            hidden_dim=int(hp["hidden_dim"]),
            dropout=float(hp["dropout"]),
        )
        state = torch.load(
            self.run_dir / "graphsage.pt",
            map_location="cpu",
            weights_only=True,
        )
        self.model.load_state_dict(state)
        self.model.eval()

        self.node_scaler = joblib.load(self.run_dir / "node_scaler.joblib")
        self.edge_scaler = joblib.load(self.run_dir / "edge_scaler.joblib")

    def predict_scores(self, df: pd.DataFrame, *, t_cutoff: int | None = None) -> np.ndarray:
        """Return edge-level risk scores in [0, 1] (not calibrated probabilities)."""
        if df.empty:
            return np.zeros(0, dtype=np.float64)

        batch = build_graph_batch(
            df,
            edge_feature_cols=self.edge_feature_cols,
            t_cutoff=t_cutoff,
            node_scaler=self.node_scaler,
            edge_scaler=self.edge_scaler,
            fit_scalers=False,
        )
        with torch.no_grad():
            logits = self.model(batch.x, batch.edge_index, batch.edge_attr)
            probs = torch.sigmoid(logits).numpy().astype(np.float64)
        return np.clip(probs, 0.0, 1.0)
