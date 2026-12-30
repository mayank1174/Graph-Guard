"""Graph tensor preparation for GraphSAGE edge-level fraud classification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
import torch

from app.data.validator import OPTIONAL_TARGET_COLUMN
from app.ml.features import FEATURE_COLUMNS

DEFAULT_EDGE_FEATURE_COLS: tuple[str, ...] = FEATURE_COLUMNS


@dataclass
class GraphBatch:
    """Container for directed transaction graph tensors."""

    x: torch.Tensor
    edge_index: torch.Tensor
    edge_attr: torch.Tensor
    edge_label: torch.Tensor | None
    account_to_idx: dict[str, int]
    node_scaler: StandardScaler
    edge_scaler: StandardScaler
    edge_feature_cols: list[str]
    node_feature_names: list[str]


def _build_node_features(
    df: pd.DataFrame,
    account_to_idx: dict[str, int],
) -> tuple[np.ndarray, list[str]]:
    """Aggregate behavioral node features strictly from the provided snapshot."""
    n_nodes = len(account_to_idx)
    names = [
        "tx_out_count",
        "tx_in_count",
        "total_sent_log1p",
        "total_recv_log1p",
        "mean_sent_log1p",
        "mean_recv_log1p",
        "is_merchant",
    ]
    feats = np.zeros((n_nodes, len(names)), dtype=np.float64)

    out_sum = np.zeros(n_nodes, dtype=np.float64)
    in_sum = np.zeros(n_nodes, dtype=np.float64)
    out_cnt = np.zeros(n_nodes, dtype=np.float64)
    in_cnt = np.zeros(n_nodes, dtype=np.float64)

    for row in df.itertuples(index=False):
        u = account_to_idx[str(row.nameOrig)]
        v = account_to_idx[str(row.nameDest)]
        amt = max(float(row.amount), 0.0)
        out_cnt[u] += 1.0
        in_cnt[v] += 1.0
        out_sum[u] += amt
        in_sum[v] += amt

    feats[:, 0] = out_cnt
    feats[:, 1] = in_cnt
    feats[:, 2] = np.log1p(out_sum)
    feats[:, 3] = np.log1p(in_sum)
    feats[:, 4] = np.log1p(np.where(out_cnt > 0, out_sum / np.maximum(out_cnt, 1.0), 0.0))
    feats[:, 5] = np.log1p(np.where(in_cnt > 0, in_sum / np.maximum(in_cnt, 1.0), 0.0))

    for acct, idx in account_to_idx.items():
        if acct.startswith("M"):
            feats[idx, 6] = 1.0

    return feats, names


def build_graph_batch(
    df: pd.DataFrame,
    *,
    edge_feature_cols: list[str] | None = None,
    t_cutoff: int | None = None,
    node_scaler: StandardScaler | None = None,
    edge_scaler: StandardScaler | None = None,
    fit_scalers: bool = True,
) -> GraphBatch:
    """Convert a featured transaction DataFrame into PyTorch graph tensors.

    Args:
        df: Transaction DataFrame containing Phase 2 engineered features.
        t_cutoff: Optional inclusive ``step`` cap to prevent future-edge leakage.
        node_scaler/edge_scaler: Pre-fit scalers (pass train scalers for val/test).
    """
    work = df.loc[df["step"] <= int(t_cutoff)].copy() if t_cutoff is not None else df.copy()
    cols = list(edge_feature_cols) if edge_feature_cols is not None else [
        c for c in DEFAULT_EDGE_FEATURE_COLS if c in work.columns
    ]
    if not cols:
        raise ValueError("No valid edge feature columns found in DataFrame.")

    accounts = sorted(set(work["nameOrig"].astype(str)).union(set(work["nameDest"].astype(str))))
    account_to_idx = {acct: i for i, acct in enumerate(accounts)}

    src = work["nameOrig"].astype(str).map(account_to_idx).to_numpy(dtype=np.int64)
    dst = work["nameDest"].astype(str).map(account_to_idx).to_numpy(dtype=np.int64)
    edge_index = torch.tensor(np.vstack([src, dst]), dtype=torch.long)

    raw_x, node_names = _build_node_features(work, account_to_idx)
    raw_e = (
        work[cols]
        .replace([np.inf, -np.inf], np.nan)
        .fillna(0.0)
        .to_numpy(dtype=np.float64)
    )

    ns = node_scaler if node_scaler is not None else StandardScaler()
    es = edge_scaler if edge_scaler is not None else StandardScaler()

    if fit_scalers:
        x_scaled = ns.fit_transform(raw_x) if len(raw_x) > 0 else raw_x
        e_scaled = es.fit_transform(raw_e) if len(raw_e) > 0 else raw_e
    else:
        x_scaled = ns.transform(raw_x) if len(raw_x) > 0 else raw_x
        e_scaled = es.transform(raw_e) if len(raw_e) > 0 else raw_e

    label_t: torch.Tensor | None = None
    if OPTIONAL_TARGET_COLUMN in work.columns:
        label_t = torch.tensor(
            work[OPTIONAL_TARGET_COLUMN].to_numpy(dtype=np.float32),
            dtype=torch.float32,
        )

    return GraphBatch(
        x=torch.tensor(x_scaled, dtype=torch.float32),
        edge_index=edge_index,
        edge_attr=torch.tensor(e_scaled, dtype=torch.float32),
        edge_label=label_t,
        account_to_idx=account_to_idx,
        node_scaler=ns,
        edge_scaler=es,
        edge_feature_cols=cols,
        node_feature_names=node_names,
    )


def maybe_to_pyg_data(batch: GraphBatch) -> Any | None:
    """Convert ``GraphBatch`` to ``torch_geometric.data.Data`` if PyG is installed."""
    try:
        from torch_geometric.data import Data
    except ImportError:  # pragma: no cover - optional dependency
        return None
    return Data(
        x=batch.x,
        edge_index=batch.edge_index,
        edge_attr=batch.edge_attr,
        edge_label=batch.edge_label,
    )
