import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import cytoscape from "cytoscape";
import {
  AlertCircle,
  Crosshair,
  Maximize2,
  Search,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import api from "../api/client";

export default function NetworkPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialAccount = searchParams.get("account") || "C900001";

  const containerRef = useRef(null);
  const cyRef = useRef(null);
  const [accountId, setAccountId] = useState(initialAccount);
  const [hops, setHops] = useState(2);
  const [highlightCycles, setHighlightCycles] = useState(false);
  const [meta, setMeta] = useState(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const [selectedEdge, setSelectedEdge] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const loadGraph = useCallback(
    async (targetId, targetHops) => {
      const cleaned = (targetId || "").trim();
      if (!cleaned) {
        setError("Enter an Account ID to explore.");
        return;
      }
      setLoading(true);
      setError("");
      setSelectedNode(null);
      setSelectedEdge(null);
      try {
        const res = await api.get(
          `/api/accounts/${encodeURIComponent(cleaned)}/graph?hops=${targetHops}&max_nodes=150`
        );
        setMeta(res.data);
        const elements = [
          ...(res.data.elements?.nodes || []),
          ...(res.data.elements?.edges || []),
        ];

        if (cyRef.current) {
          cyRef.current.destroy();
          cyRef.current = null;
        }
        if (containerRef.current && elements.length > 0) {
          const cy = cytoscape({
            container: containerRef.current,
            elements,
            layout: { name: "cose", animate: false, padding: 36, nodeRepulsion: 6000 },
            style: [
              {
                selector: "node",
                style: {
                  label: "data(label)",
                  "font-family": "JetBrains Mono, monospace",
                  "font-size": 9,
                  "text-valign": "bottom",
                  "text-margin-y": 5,
                  color: "#cbd5e1",
                  "background-color": (ele) => {
                    if (ele.data("is_center")) return "#3b82f6";
                    if (ele.data("cycle_count") > 0) return "#ef4444";
                    if (ele.data("structural_risk_score") >= 0.4) return "#f59e0b";
                    if (ele.data("is_merchant")) return "#0ea5e9";
                    return "#10b981";
                  },
                  width: (ele) => (ele.data("is_center") ? 34 : 22),
                  height: (ele) => (ele.data("is_center") ? 34 : 22),
                  "border-width": (ele) => (ele.data("is_center") ? 3 : 2),
                  "border-color": (ele) => (ele.data("is_center") ? "#93c5fd" : "#0a0e17"),
                },
              },
              {
                selector: "node:selected",
                style: {
                  "border-color": "#ffffff",
                  "border-width": 3,
                },
              },
              {
                selector: "edge",
                style: {
                  width: (ele) => Math.min(5, 1.5 + Math.log10((ele.data("total_amount") || 1) + 1) * 0.5),
                  "line-color": "#334155",
                  "target-arrow-color": "#64748b",
                  "target-arrow-shape": "triangle",
                  "arrow-scale": 0.9,
                  "curve-style": "bezier",
                  opacity: 0.85,
                },
              },
              {
                selector: "edge:selected",
                style: {
                  "line-color": "#3b82f6",
                  "target-arrow-color": "#60a5fa",
                  opacity: 1,
                },
              },
              {
                selector: ".dimmed",
                style: {
                  opacity: 0.18,
                },
              },
            ],
          });

          cy.on("tap", "node", (evt) => {
            setSelectedEdge(null);
            setSelectedNode(evt.target.data());
          });

          cy.on("tap", "edge", (evt) => {
            setSelectedNode(null);
            setSelectedEdge(evt.target.data());
          });

          cy.on("tap", (evt) => {
            if (evt.target === cy) {
              setSelectedNode(null);
              setSelectedEdge(null);
            }
          });

          cyRef.current = cy;
        }
      } catch (err) {
        setError(err.response?.data?.detail || "Could not load account graph.");
      } finally {
        setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    loadGraph(initialAccount, hops);
    return () => {
      if (cyRef.current) {
        cyRef.current.destroy();
        cyRef.current = null;
      }
    };
  }, [initialAccount, hops, loadGraph]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().removeClass("dimmed");
    if (highlightCycles) {
      cy.nodes().forEach((n) => {
        if ((n.data("cycle_count") || 0) <= 0 && !n.data("is_center")) {
          n.addClass("dimmed");
        }
      });
      cy.edges().forEach((e) => {
        const srcCycle = (e.source().data("cycle_count") || 0) > 0;
        const dstCycle = (e.target().data("cycle_count") || 0) > 0;
        if (!(srcCycle && dstCycle)) {
          e.addClass("dimmed");
        }
      });
    }
  }, [highlightCycles, meta]);

  const exploreAccount = (targetId) => {
    const cleaned = targetId.trim();
    if (!cleaned) return;
    setAccountId(cleaned);
    setSearchParams({ account: cleaned });
  };

  const handleSearch = (e) => {
    e.preventDefault();
    exploreAccount(accountId);
  };

  const handleZoomIn = () => {
    if (!cyRef.current) return;
    cyRef.current.zoom({ level: cyRef.current.zoom() * 1.25, renderedPosition: { x: cyRef.current.width() / 2, y: cyRef.current.height() / 2 } });
  };

  const handleZoomOut = () => {
    if (!cyRef.current) return;
    cyRef.current.zoom({ level: cyRef.current.zoom() * 0.8, renderedPosition: { x: cyRef.current.width() / 2, y: cyRef.current.height() / 2 } });
  };

  const handleFit = () => {
    if (!cyRef.current) return;
    cyRef.current.fit(undefined, 36);
  };

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-white">Network Analysis</h2>
        <p className="mt-0.5 text-xs text-slate-400">
          Interactive directed ego-graph extracted from backend transaction records (capped at 150 nodes).
        </p>
      </div>

      <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
        <form onSubmit={handleSearch} className="flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              value={accountId}
              onChange={(e) => setAccountId(e.target.value)}
              placeholder="Account ID (e.g., C900001)"
              className="w-full rounded-lg border border-navy-700 bg-navy-950 py-2 pl-8 pr-3 text-xs text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            value={hops}
            onChange={(e) => setHops(Number(e.target.value))}
            className="rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
          >
            <option value={1}>1 hop</option>
            <option value={2}>2 hops</option>
            <option value={3}>3 hops</option>
          </select>

          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50 transition"
          >
            <Crosshair className="h-3.5 w-3.5" /> Explore
          </button>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={highlightCycles}
              onChange={(e) => setHighlightCycles(e.target.checked)}
              className="rounded border-navy-700 bg-navy-900 accent-red-500"
            />
            Isolate cycle nodes
          </label>

          {meta && (
            <span className="ml-auto text-xs text-slate-400 tabular-nums">
              {meta.node_count} nodes · {meta.edge_count} edges
              {meta.truncated ? " (capped)" : ""}
            </span>
          )}
        </form>
      </div>

      {error && (
        <div className="flex items-center gap-2.5 rounded-lg border border-red-500/35 bg-red-500/10 px-4 py-3 text-xs text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-4">
        <div className="relative overflow-hidden rounded-xl border border-navy-800 bg-navy-900 lg:col-span-3">
          <div className="absolute right-3 top-3 z-10 flex items-center gap-1 rounded-lg border border-navy-700 bg-navy-950/90 p-1">
            <button
              type="button"
              onClick={handleZoomIn}
              title="Zoom in"
              aria-label="Zoom in"
              className="rounded p-1.5 text-slate-300 hover:bg-navy-800 hover:text-white"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleZoomOut}
              title="Zoom out"
              aria-label="Zoom out"
              className="rounded p-1.5 text-slate-300 hover:bg-navy-800 hover:text-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleFit}
              title="Fit to screen"
              aria-label="Fit to screen"
              className="rounded p-1.5 text-slate-300 hover:bg-navy-800 hover:text-white"
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </button>
          </div>

          <div ref={containerRef} className="h-[540px] w-full" />

          {loading && (
            <div className="absolute inset-0 z-20 flex items-center justify-center bg-navy-950/70 text-xs text-slate-300">
              Loading account subgraph…
            </div>
          )}

          {!loading && meta && meta.node_count === 0 && (
            <div className="absolute inset-0 z-10 flex items-center justify-center px-6 text-center text-xs text-slate-500">
              No transactions found for account{" "}
              <span className="mx-1 font-mono text-slate-300">{meta.center_account}</span>.
              Upload a CSV or search another account ID.
            </div>
          )}
        </div>

        <div className="flex flex-col gap-4 rounded-xl border border-navy-800 bg-navy-900 p-4 text-xs">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Legend
            </h3>
            <div className="mt-2.5 space-y-1.5 text-slate-300">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-blue-500" />
                Selected center
              </div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-red-500" />
                Cycle participant
              </div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-amber-500" />
                Elevated structural risk
              </div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-sky-500" />
                Merchant account
              </div>
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-500" />
                Standard account
              </div>
            </div>
          </div>

          <hr className="border-navy-800" />

          <div className="flex-1">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Inspector
            </h3>

            {selectedNode ? (
              <div className="mt-3 space-y-2.5">
                <div className="rounded-lg border border-navy-800 bg-navy-950 p-3">
                  <p className="text-[10px] uppercase tracking-wider text-slate-500">Account Node</p>
                  <p className="mt-0.5 font-mono text-sm font-semibold text-blue-300">
                    {selectedNode.id}
                  </p>
                </div>
                <dl className="space-y-1.5 text-xs">
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Degree</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">{selectedNode.degree}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Cycles</dt>
                    <dd
                      className={`font-mono tabular-nums ${
                        selectedNode.cycle_count > 0 ? "text-red-400 font-semibold" : "text-slate-200"
                      }`}
                    >
                      {selectedNode.cycle_count}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Structural Risk</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">
                      {Number(selectedNode.structural_risk_score || 0).toFixed(3)}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Community</dt>
                    <dd className="font-mono text-slate-200">{selectedNode.community_id ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Total Sent</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">
                      {Number(selectedNode.total_sent || 0).toLocaleString()}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Total Received</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">
                      {Number(selectedNode.total_received || 0).toLocaleString()}
                    </dd>
                  </div>
                </dl>
                {!selectedNode.is_center && (
                  <button
                    type="button"
                    onClick={() => exploreAccount(selectedNode.id)}
                    className="w-full rounded-lg border border-blue-500/30 bg-blue-500/10 py-2 text-xs font-medium text-blue-300 hover:bg-blue-500/20 transition"
                  >
                    Center graph on {selectedNode.id}
                  </button>
                )}
              </div>
            ) : selectedEdge ? (
              <div className="mt-3 space-y-2.5">
                <div className="rounded-lg border border-navy-800 bg-navy-950 p-3">
                  <p className="text-[10px] uppercase tracking-wider text-slate-500">Transfer Edge</p>
                  <p className="mt-0.5 break-all font-mono text-xs font-medium text-blue-300">
                    {selectedEdge.source} → {selectedEdge.target}
                  </p>
                </div>
                <dl className="space-y-1.5 text-xs">
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Transactions</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">{selectedEdge.tx_count}</dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Total Amount</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">
                      {Number(selectedEdge.total_amount || 0).toLocaleString()}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Max Amount</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">
                      {Number(selectedEdge.max_amount || 0).toLocaleString()}
                    </dd>
                  </div>
                  <div className="flex justify-between">
                    <dt className="text-slate-400">Step Range</dt>
                    <dd className="font-mono text-slate-200 tabular-nums">
                      {selectedEdge.first_step}–{selectedEdge.last_step}
                    </dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-slate-400">Types</dt>
                    <dd className="text-right font-mono text-slate-200">
                      {(selectedEdge.types || []).join(", ") || "—"}
                    </dd>
                  </div>
                </dl>
              </div>
            ) : (
              <p className="mt-3 text-slate-500">
                Click any node or directed edge in the graph to inspect details.
              </p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
