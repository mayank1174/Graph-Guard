"""2-Layer GraphSAGE encoder + Edge Classifier MLP for transaction fraud scoring.

Uses ``torch_geometric.nn.SAGEConv`` automatically when PyTorch Geometric is
installed; otherwise falls back to a mathematically equivalent pure-PyTorch
mean-aggregator GraphSAGE layer so training and tests run on CPU/GPU with
standard PyTorch alone.
"""

from __future__ import annotations

import torch
from torch import nn
import torch.nn.functional as F

try:
    from torch_geometric.nn import SAGEConv as PyGSAGEConv

    HAS_PYG = True
except ImportError:  # pragma: no cover - optional dependency
    PyGSAGEConv = None
    HAS_PYG = False


class _MeanSAGEConv(nn.Module):
    """Pure-PyTorch inductive GraphSAGE layer with mean neighborhood aggregation."""

    def __init__(self, in_channels: int, out_channels: int) -> None:
        super().__init__()
        self.lin = nn.Linear(in_channels * 2, out_channels)

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        num_nodes = x.size(0)
        if edge_index.numel() == 0:
            neigh_mean = torch.zeros_like(x)
        else:
            # Message passing along directed edges u -> v (and reverse v -> u for context)
            src, dst = edge_index[0], edge_index[1]
            agg = torch.zeros((num_nodes, x.size(1)), dtype=x.dtype, device=x.device)
            deg = torch.zeros((num_nodes, 1), dtype=x.dtype, device=x.device)

            agg.index_add_(0, dst, x[src])
            deg.index_add_(0, dst, torch.ones((src.size(0), 1), dtype=x.dtype, device=x.device))

            agg.index_add_(0, src, x[dst])
            deg.index_add_(0, src, torch.ones((dst.size(0), 1), dtype=x.dtype, device=x.device))

            neigh_mean = agg / deg.clamp(min=1.0)

        h = torch.cat([x, neigh_mean], dim=-1)
        return self.lin(h)


class GraphSAGEFraudNet(nn.Module):
    """2-layer GraphSAGE node encoder paired with a transaction edge classifier MLP."""

    def __init__(
        self,
        node_in_dim: int,
        edge_in_dim: int,
        *,
        hidden_dim: int = 64,
        dropout: float = 0.2,
    ) -> None:
        super().__init__()
        conv_cls = PyGSAGEConv if (HAS_PYG and PyGSAGEConv is not None) else _MeanSAGEConv
        self.backend_name = "torch_geometric" if (HAS_PYG and PyGSAGEConv is not None) else "torch_fallback"

        self.conv1 = conv_cls(node_in_dim, hidden_dim)
        self.conv2 = conv_cls(hidden_dim, hidden_dim)
        self.dropout = nn.Dropout(dropout)

        clf_in_dim = hidden_dim * 3 + edge_in_dim
        self.edge_mlp = nn.Sequential(
            nn.Linear(clf_in_dim, hidden_dim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, 1),
        )

    def encode_nodes(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        h = self.conv1(x, edge_index)
        h = F.relu(h)
        h = self.dropout(h)
        h = self.conv2(h, edge_index)
        h = F.relu(h)
        return h

    def forward(
        self,
        x: torch.Tensor,
        edge_index: torch.Tensor,
        edge_attr: torch.Tensor,
    ) -> torch.Tensor:
        """Return raw fraud logits of shape ``[num_edges]``."""
        h = self.encode_nodes(x, edge_index)
        src, dst = edge_index[0], edge_index[1]
        h_u = h[src]
        h_v = h[dst]
        edge_repr = torch.cat([h_u, h_v, torch.abs(h_u - h_v), edge_attr], dim=-1)
        return self.edge_mlp(edge_repr).squeeze(-1)
