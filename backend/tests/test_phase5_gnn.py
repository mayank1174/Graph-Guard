from pathlib import Path
import sys

import numpy as np
import pandas as pd
import torch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.data.generate_sample import generate_synthetic_sample
from app.data.validator import validate_paysim_dataframe
from app.gnn.data import build_graph_batch
from app.gnn.model import GraphSAGEFraudNet
from app.gnn.predict import GNNFraudPredictor
from app.gnn.train import train_graphsage
from app.ml.features import build_feature_matrix, temporal_train_val_test_split


def _make_splits(tmp_path: Path):
    csv_path = tmp_path / "gnn_smoke.csv"
    generate_synthetic_sample(csv_path, n_rows=260, seed=13)
    valid_df, _, _ = validate_paysim_dataframe(pd.read_csv(csv_path))
    featured_df, cols = build_feature_matrix(valid_df)
    train_df, val_df, test_df, _ = temporal_train_val_test_split(
        featured_df, train_frac=0.65, val_frac=0.15
    )
    return train_df, val_df, test_df, cols


def test_graph_batch_shapes_and_forward_pass(tmp_path: Path):
    train_df, _, _, cols = _make_splits(tmp_path)
    batch = build_graph_batch(train_df, edge_feature_cols=cols)

    assert batch.edge_index.shape == (2, len(train_df))
    assert batch.edge_attr.shape == (len(train_df), len(cols))

    model = GraphSAGEFraudNet(
        node_in_dim=batch.x.size(1),
        edge_in_dim=batch.edge_attr.size(1),
        hidden_dim=16,
    )
    logits = model(batch.x, batch.edge_index, batch.edge_attr)
    assert logits.shape == (len(train_df),)
    assert torch.isfinite(logits).all()


def test_train_save_reload_graphsage(tmp_path: Path):
    train_df, val_df, test_df, cols = _make_splits(tmp_path)
    out_dir = tmp_path / "gnn_artifacts"

    manifest = train_graphsage(
        train_df,
        val_df,
        test_df,
        edge_feature_cols=cols,
        hidden_dim=16,
        epochs=5,
        output_dir=out_dir,
        run_id="unit_gnn",
    )

    run_dir = out_dir / "unit_gnn"
    assert (run_dir / "graphsage.pt").exists()
    assert (run_dir / "manifest.json").exists()
    assert len(manifest["training_history"]) >= 2

    predictor = GNNFraudPredictor(run_dir)
    scores = predictor.predict_scores(test_df)
    assert len(scores) == len(test_df)
    assert np.all((scores >= 0.0) & (scores <= 1.0))
