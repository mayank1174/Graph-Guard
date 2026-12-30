"""Train, evaluate, and persist the GraphSAGE transaction edge classifier."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import torch
from torch import nn

from app.gnn.data import build_graph_batch
from app.gnn.model import GraphSAGEFraudNet
from app.ml.metrics import compute_fraud_metrics, select_best_f1_threshold


def train_graphsage(
    train_df: pd.DataFrame,
    val_df: pd.DataFrame,
    test_df: pd.DataFrame,
    *,
    edge_feature_cols: list[str] | None = None,
    hidden_dim: int = 64,
    epochs: int = 40,
    lr: float = 1e-3,
    weight_decay: float = 1e-4,
    dropout: float = 0.2,
    output_dir: Path = Path("artifacts/gnn"),
    run_id: str | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Train GraphSAGE strictly on the train snapshot and save versioned artifacts."""
    torch.manual_seed(seed)
    np.random.seed(seed)

    train_batch = build_graph_batch(
        train_df,
        edge_feature_cols=edge_feature_cols,
        fit_scalers=True,
    )
    if train_batch.edge_label is None:
        raise ValueError("Training DataFrame must include 'isFraud' labels.")

    val_batch = build_graph_batch(
        val_df,
        edge_feature_cols=train_batch.edge_feature_cols,
        node_scaler=train_batch.node_scaler,
        edge_scaler=train_batch.edge_scaler,
        fit_scalers=False,
    )
    test_batch = build_graph_batch(
        test_df,
        edge_feature_cols=train_batch.edge_feature_cols,
        node_scaler=train_batch.node_scaler,
        edge_scaler=train_batch.edge_scaler,
        fit_scalers=False,
    )

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = GraphSAGEFraudNet(
        node_in_dim=train_batch.x.size(1),
        edge_in_dim=train_batch.edge_attr.size(1),
        hidden_dim=hidden_dim,
        dropout=dropout,
    ).to(device)

    y_tr = train_batch.edge_label.to(device)
    pos_count = float(y_tr.sum().item())
    neg_count = float(len(y_tr) - pos_count)
    pos_weight = torch.tensor([neg_count / max(pos_count, 1.0)], device=device)

    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)

    x_tr = train_batch.x.to(device)
    ei_tr = train_batch.edge_index.to(device)
    ea_tr = train_batch.edge_attr.to(device)

    history: list[dict[str, float]] = []
    for epoch in range(1, epochs + 1):
        model.train()
        optimizer.zero_grad()
        logits = model(x_tr, ei_tr, ea_tr)
        loss = criterion(logits, y_tr)
        loss.backward()
        optimizer.step()
        if epoch == 1 or epoch == epochs or epoch % 10 == 0:
            history.append({"epoch": float(epoch), "train_loss": round(float(loss.item()), 6)})

    model.eval()
    with torch.no_grad():
        val_probs = (
            torch.sigmoid(
                model(
                    val_batch.x.to(device),
                    val_batch.edge_index.to(device),
                    val_batch.edge_attr.to(device),
                )
            )
            .cpu()
            .numpy()
        )
        test_probs = (
            torch.sigmoid(
                model(
                    test_batch.x.to(device),
                    test_batch.edge_index.to(device),
                    test_batch.edge_attr.to(device),
                )
            )
            .cpu()
            .numpy()
        )

    y_val = val_batch.edge_label.numpy().astype(np.int8) if val_batch.edge_label is not None else np.zeros(len(val_probs), dtype=np.int8)
    y_test = test_batch.edge_label.numpy().astype(np.int8) if test_batch.edge_label is not None else np.zeros(len(test_probs), dtype=np.int8)

    threshold = select_best_f1_threshold(y_val, val_probs)
    val_metrics = compute_fraud_metrics(y_val, val_probs, threshold=threshold)
    test_metrics = compute_fraud_metrics(y_test, test_probs, threshold=threshold)

    run_name = run_id or datetime.now(timezone.utc).strftime("gnn_%Y%m%d_%H%M%S")
    run_dir = output_dir / run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    torch.save(model.state_dict(), run_dir / "graphsage.pt")
    joblib.dump(train_batch.node_scaler, run_dir / "node_scaler.joblib")
    joblib.dump(train_batch.edge_scaler, run_dir / "edge_scaler.joblib")

    manifest: dict[str, Any] = {
        "run_id": run_name,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "model_architecture": "GraphSAGE_2Layer_EdgeMLP",
        "conv_backend": model.backend_name,
        "device": str(device),
        "hyperparameters": {
            "hidden_dim": hidden_dim,
            "epochs": epochs,
            "lr": lr,
            "weight_decay": weight_decay,
            "dropout": dropout,
            "pos_weight": round(float(pos_weight.item()), 4),
        },
        "node_in_dim": int(train_batch.x.size(1)),
        "edge_in_dim": int(train_batch.edge_attr.size(1)),
        "node_feature_names": train_batch.node_feature_names,
        "edge_feature_cols": train_batch.edge_feature_cols,
        "selected_threshold": threshold,
        "val_metrics": val_metrics,
        "test_metrics": test_metrics,
        "training_history": history,
        "artifacts": {
            "model_weights": str(run_dir / "graphsage.pt"),
            "node_scaler": str(run_dir / "node_scaler.joblib"),
            "edge_scaler": str(run_dir / "edge_scaler.joblib"),
        },
        "disclaimer": (
            "Metrics reflect the provided splits only. Raw GNN scores are not calibrated "
            "probabilities unless explicitly calibrated on a held-out split."
        ),
    }

    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Phase 5 GraphSAGE fraud detector.")
    parser.add_argument("--train", required=True, type=Path)
    parser.add_argument("--val", required=True, type=Path)
    parser.add_argument("--test", required=True, type=Path)
    parser.add_argument("--epochs", default=40, type=int)
    parser.add_argument("--hidden-dim", default=64, type=int)
    parser.add_argument("--output-dir", default=Path("artifacts/gnn"), type=Path)
    parser.add_argument("--run-id", default=None, type=str)
    args = parser.parse_args()

    manifest = train_graphsage(
        pd.read_parquet(args.train),
        pd.read_parquet(args.val),
        pd.read_parquet(args.test),
        epochs=args.epochs,
        hidden_dim=args.hidden_dim,
        output_dir=args.output_dir,
        run_id=args.run_id,
    )
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
