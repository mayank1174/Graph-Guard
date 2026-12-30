"""Temporally safe NetworkX graph construction and structural metric extraction."""

from __future__ import annotations

from typing import Any

import networkx as nx
import pandas as pd


class TemporalGraphBuilder:
    """Builds directed account graphs strictly from transactions with step <= t_cutoff."""

    @staticmethod
    def build(df: pd.DataFrame, *, t_cutoff: int | None = None) -> nx.DiGraph:
        """Construct a weighted directed transaction graph.

        Args:
            df: Validated transaction DataFrame containing PaySim columns.
            t_cutoff: Optional inclusive upper bound on ``step`` to prevent future-edge leakage.
        """
        if t_cutoff is not None:
            work = df.loc[df["step"] <= int(t_cutoff)]
        else:
            work = df

        graph = nx.DiGraph()
        if work.empty:
            return graph

        for row in work.itertuples(index=False):
            u = str(row.nameOrig)
            v = str(row.nameDest)
            amt = float(row.amount)
            step = int(row.step)
            tx_type = str(row.type)

            if not graph.has_node(u):
                graph.add_node(
                    u,
                    total_sent=0.0,
                    total_received=0.0,
                    tx_out_count=0,
                    tx_in_count=0,
                    is_merchant=u.startswith("M"),
                )
            if not graph.has_node(v):
                graph.add_node(
                    v,
                    total_sent=0.0,
                    total_received=0.0,
                    tx_out_count=0,
                    tx_in_count=0,
                    is_merchant=v.startswith("M"),
                )

            graph.nodes[u]["total_sent"] += amt
            graph.nodes[u]["tx_out_count"] += 1
            graph.nodes[v]["total_received"] += amt
            graph.nodes[v]["tx_in_count"] += 1

            if graph.has_edge(u, v):
                edge = graph[u][v]
                edge["tx_count"] += 1
                edge["total_amount"] += amt
                edge["max_amount"] = max(edge["max_amount"], amt)
                edge["first_step"] = min(edge["first_step"], step)
                edge["last_step"] = max(edge["last_step"], step)
                edge["types"].add(tx_type)
            else:
                graph.add_edge(
                    u,
                    v,
                    tx_count=1,
                    total_amount=amt,
                    max_amount=amt,
                    first_step=step,
                    last_step=step,
                    types={tx_type},
                )

        return graph


def _count_short_cycles_by_node(
    graph: nx.DiGraph,
    *,
    max_cycle_length: int = 4,
) -> dict[str, int]:
    """Count participation in directed cycles up to ``max_cycle_length``."""
    counts: dict[str, int] = {str(n): 0 for n in graph.nodes()}
    if graph.number_of_nodes() == 0 or graph.number_of_edges() == 0:
        return counts

    # Only inspect strongly connected components with >= 2 nodes (cycles cannot span SCCs)
    for scc in nx.strongly_connected_components(graph):
        if len(scc) < 2:
            continue
        sub = graph.subgraph(scc)
        for cycle in nx.simple_cycles(sub, length_bound=max_cycle_length):
            for node in cycle:
                counts[str(node)] += 1
    return counts


def compute_account_graph_metrics(
    graph: nx.DiGraph,
    *,
    max_betweenness_nodes: int = 200,
    max_cycle_length: int = 4,
) -> dict[str, dict[str, Any]]:
    """Compute degree, PageRank, betweenness, community, component, and cycle stats."""
    n = graph.number_of_nodes()
    if n == 0:
        return {}

    pagerank = nx.pagerank(graph, weight="total_amount") if graph.number_of_edges() > 0 else {
        node: 0.0 for node in graph.nodes()
    }

    if n <= 2 or graph.number_of_edges() == 0:
        betweenness = {node: 0.0 for node in graph.nodes()}
    else:
        k = min(max_betweenness_nodes, n) if n > max_betweenness_nodes else None
        betweenness = nx.betweenness_centrality(graph, k=k, normalized=True, seed=42)

    # Weakly connected component sizes
    wcc_size: dict[str, int] = {}
    for comp in nx.weakly_connected_components(graph):
        sz = len(comp)
        for node in comp:
            wcc_size[str(node)] = sz

    # Community detection on undirected projection
    community_id: dict[str, str] = {}
    undirected = graph.to_undirected()
    if undirected.number_of_edges() > 0:
        communities = list(nx.community.greedy_modularity_communities(undirected))
        for cid, members in enumerate(communities):
            label = f"comm_{cid}"
            for node in members:
                community_id[str(node)] = label
    else:
        for idx, node in enumerate(graph.nodes()):
            community_id[str(node)] = f"comm_{idx}"

    cycle_counts = _count_short_cycles_by_node(graph, max_cycle_length=max_cycle_length)

    metrics: dict[str, dict[str, Any]] = {}
    for node in graph.nodes():
        key = str(node)
        ndata = graph.nodes[node]
        in_deg = int(graph.in_degree(node))
        out_deg = int(graph.out_degree(node))
        metrics[key] = {
            "in_degree": in_deg,
            "out_degree": out_deg,
            "degree": in_deg + out_deg,
            "pagerank": round(float(pagerank.get(node, 0.0)), 6),
            "betweenness": round(float(betweenness.get(node, 0.0)), 6),
            "community_id": community_id.get(key, "comm_0"),
            "wcc_size": int(wcc_size.get(key, 1)),
            "cycle_count": int(cycle_counts.get(key, 0)),
            "total_sent": round(float(ndata.get("total_sent", 0.0)), 2),
            "total_received": round(float(ndata.get("total_received", 0.0)), 2),
        }
    return metrics
