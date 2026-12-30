"""Graph-based structural risk scoring and Cytoscape.js ego-graph extraction."""

from __future__ import annotations

from collections import deque
from typing import Any

import networkx as nx
import numpy as np
import pandas as pd

from app.graph.builder import TemporalGraphBuilder, compute_account_graph_metrics


def _score_node_structural_risk(
    node_metrics: dict[str, Any],
    max_degree: int,
    max_betweenness: float,
) -> float:
    """Compute a normalized [0, 1] heuristic structural risk indicator for one account."""
    deg_norm = (node_metrics["degree"] / max_degree) if max_degree > 0 else 0.0
    btw_norm = (
        (node_metrics["betweenness"] / max_betweenness) if max_betweenness > 0.0 else 0.0
    )
    cycle_flag = min(node_metrics["cycle_count"] / 2.0, 1.0)
    score = 0.45 * cycle_flag + 0.30 * btw_norm + 0.25 * deg_norm
    return float(np.clip(score, 0.0, 1.0))


def compute_graph_risk_features(
    df: pd.DataFrame,
    *,
    t_cutoff: int | None = None,
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Build a temporal graph and attach structural features + ``graph_risk_score``."""
    graph = TemporalGraphBuilder.build(df, t_cutoff=t_cutoff)
    node_metrics = compute_account_graph_metrics(graph)

    max_deg = max((m["degree"] for m in node_metrics.values()), default=1)
    max_btw = max((m["betweenness"] for m in node_metrics.values()), default=0.0)

    node_risk: dict[str, float] = {
        nid: _score_node_structural_risk(m, max_deg, max_btw)
        for nid, m in node_metrics.items()
    }
    for nid, score in node_risk.items():
        node_metrics[nid]["structural_risk_score"] = round(score, 6)

    out = df.copy()
    orig_ids = out["nameOrig"].astype(str)
    dest_ids = out["nameDest"].astype(str)

    out["orig_graph_degree"] = orig_ids.map(
        lambda x: node_metrics.get(x, {}).get("degree", 0)
    )
    out["dest_graph_degree"] = dest_ids.map(
        lambda x: node_metrics.get(x, {}).get("degree", 0)
    )
    out["orig_betweenness"] = orig_ids.map(
        lambda x: node_metrics.get(x, {}).get("betweenness", 0.0)
    )
    out["dest_betweenness"] = dest_ids.map(
        lambda x: node_metrics.get(x, {}).get("betweenness", 0.0)
    )
    out["orig_cycle_count"] = orig_ids.map(
        lambda x: node_metrics.get(x, {}).get("cycle_count", 0)
    )
    out["dest_cycle_count"] = dest_ids.map(
        lambda x: node_metrics.get(x, {}).get("cycle_count", 0)
    )
    out["graph_risk_score"] = np.clip(
        np.maximum(
            orig_ids.map(lambda x: node_risk.get(x, 0.0)).to_numpy(dtype=np.float64),
            dest_ids.map(lambda x: node_risk.get(x, 0.0)).to_numpy(dtype=np.float64),
        ),
        0.0,
        1.0,
    )
    return out, node_metrics


def extract_ego_graph_json(
    graph: nx.DiGraph,
    account_id: str,
    *,
    hops: int = 2,
    max_nodes: int = 150,
    node_metrics: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return a bounded k-hop ego-graph payload formatted for Cytoscape.js."""
    center = str(account_id)
    if center not in graph:
        return {
            "center_account": center,
            "hops": hops,
            "truncated": False,
            "node_count": 0,
            "edge_count": 0,
            "elements": {"nodes": [], "edges": []},
        }

    visited: set[str] = {center}
    queue: deque[tuple[str, int]] = deque([(center, 0)])
    truncated = False

    while queue:
        curr, depth = queue.popleft()
        if depth >= hops:
            continue
        neighbors = list(graph.successors(curr)) + list(graph.predecessors(curr))
        for nb in neighbors:
            nb_str = str(nb)
            if nb_str in visited:
                continue
            if len(visited) >= max_nodes:
                truncated = True
                break
            visited.add(nb_str)
            queue.append((nb_str, depth + 1))
        if truncated:
            break

    sub = graph.subgraph(visited)
    nodes_payload = []
    for n in sub.nodes():
        nid = str(n)
        ndata = sub.nodes[n]
        extra = (node_metrics or {}).get(nid, {})
        nodes_payload.append(
            {
                "data": {
                    "id": nid,
                    "label": nid,
                    "is_center": nid == center,
                    "is_merchant": bool(ndata.get("is_merchant", False)),
                    "total_sent": round(float(ndata.get("total_sent", 0.0)), 2),
                    "total_received": round(float(ndata.get("total_received", 0.0)), 2),
                    "degree": int(extra.get("degree", sub.degree(n))),
                    "cycle_count": int(extra.get("cycle_count", 0)),
                    "community_id": extra.get("community_id"),
                    "structural_risk_score": float(
                        extra.get("structural_risk_score", 0.0)
                    ),
                }
            }
        )

    edges_payload = []
    for u, v, edata in sub.edges(data=True):
        edges_payload.append(
            {
                "data": {
                    "id": f"{u}->{v}",
                    "source": str(u),
                    "target": str(v),
                    "tx_count": int(edata.get("tx_count", 1)),
                    "total_amount": round(float(edata.get("total_amount", 0.0)), 2),
                    "max_amount": round(float(edata.get("max_amount", 0.0)), 2),
                    "first_step": int(edata.get("first_step", 0)),
                    "last_step": int(edata.get("last_step", 0)),
                    "types": sorted(edata.get("types", [])),
                }
            }
        )

    return {
        "center_account": center,
        "hops": hops,
        "truncated": truncated,
        "node_count": len(nodes_payload),
        "edge_count": len(edges_payload),
        "elements": {"nodes": nodes_payload, "edges": edges_payload},
    }
