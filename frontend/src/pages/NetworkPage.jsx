import { useEffect, useRef, useState } from "react";
import cytoscape from "cytoscape";
import { Search } from "lucide-react";
import api from "../api/client";

export default function NetworkPage() {
  const containerRef = useRef(null);
  const cyRef = useRef(null);
  const [accountId, setAccountId] = useState("C900001");
  const [hops, setHops] = useState(2);
  const [meta, setMeta] = useState(null);
  const [selectedNode, setSelectedNode] = useState(null);
  const [error, setError] = useState("");

  const loadGraph = async (targetId = accountId, targetHops = hops) => {
    setError("");
    try {
      const res = await api.get(
        `/api/accounts/${encodeURIComponent(targetId.trim())}/graph?hops=${targetHops}&max_nodes=150`
      );
      setMeta(res.data);
      const elements = [
        ...(res.data.elements?.nodes || []),
        ...(res.data.elements?.edges || []),
      ];

      if (cyRef.current) {
        cyRef.current.destroy();
      }
      if (containerRef.current) {
        cyRef.current = cytoscape({
          container: containerRef.current,
          elements,
          layout: { name: "cose", animate: false, padding: 30 },
          style: [
            {
              selector: "node",
              style: {
                label: "data(label)",
                "font-size": 10,
                color: "#e2e8f0",
                "background-color": (ele) => {
                  if (ele.data("is_center")) return "#6366f1";
                  if (ele.data("cycle_count") > 0) return "#f43f5e";
                  if (ele.data("structural_risk_score") >= 0.4) return "#f59e0b";
                  if (ele.data("is_merchant")) return "#0ea5e9";
                  return "#10b981";
                },
                width: (ele) => (ele.data("is_center") ? 38 : 26),
                height: (ele) => (ele.data("is_center") ? 38 : 26),
                "border-width": 2,
                "border-color": "#0f172a",
              },
            },
            {
              selector: "edge",
              style: {
                width: 2,
                "line-color": "#475569",
                "target-arrow-color": "#64748b",
                "target-arrow-shape": "triangle",
                "curve-style": "bezier",
              },
            },
          ],
        });

        cyRef.current.on("tap", "node", (evt) => {
          setSelectedNode(evt.target.data());
        });
      }
    } catch (err) {
      setError(err.response?.data?.detail || "Could not load account graph.");
    }
  };

  useEffect(() => {
    loadGraph();
    return () => {
      if (cyRef.current) cyRef.current.destroy();
    };
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-bold text-white">Account Network Analysis</h2>
        <p className="text-sm text-slate-400">
          Interactive Cytoscape.js directed ego-graph (bounded to 150 nodes for responsiveness).
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <input
          value={accountId}
          onChange={(e) => setAccountId(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && loadGraph()}
          placeholder="Account ID (e.g., C900001)"
          className="w-60 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
        />
        <select
          value={hops}
          onChange={(e) => setHops(Number(e.target.value))}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
        >
          <option value={1}>1 hop</option>
          <option value={2}>2 hops</option>
          <option value={3}>3 hops</option>
        </select>
        <button
          onClick={() => loadGraph()}
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
        >
          <Search className="h-4 w-4" /> Explore
        </button>
        {meta && (
          <span className="text-xs text-slate-400">
            {meta.node_count} nodes · {meta.edge_count} edges
            {meta.truncated ? " (capped)" : ""}
          </span>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-4">
        <div
          ref={containerRef}
          className="h-[520px] rounded-xl border border-slate-800 bg-slate-900 lg:col-span-3"
        />
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-4 text-xs space-y-3">
          <h3 className="text-sm font-semibold text-white">Node Legend & Inspector</h3>
          <div className="space-y-1.5 text-slate-400">
            <div><span className="inline-block h-2.5 w-2.5 rounded-full bg-indigo-500 mr-2" />Selected center</div>
            <div><span className="inline-block h-2.5 w-2.5 rounded-full bg-rose-500 mr-2" />Cycle participant</div>
            <div><span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-500 mr-2" />Elevated structural risk</div>
            <div><span className="inline-block h-2.5 w-2.5 rounded-full bg-sky-500 mr-2" />Merchant account</div>
            <div><span className="inline-block h-2.5 w-2.5 rounded-full bg-emerald-500 mr-2" />Standard account</div>
          </div>
          <hr className="border-slate-800" />
          {selectedNode ? (
            <div className="space-y-1.5 font-mono text-slate-200">
              <p className="text-indigo-300 font-bold">{selectedNode.id}</p>
              <p>Degree: {selectedNode.degree}</p>
              <p>Cycles: {selectedNode.cycle_count}</p>
              <p>Community: {selectedNode.community_id || "—"}</p>
              <p>Sent: {Number(selectedNode.total_sent || 0).toLocaleString()}</p>
              <p>Received: {Number(selectedNode.total_received || 0).toLocaleString()}</p>
            </div>
          ) : (
            <p className="text-slate-500">Click any node in the graph to inspect details.</p>
          )}
        </div>
      </div>
    </div>
  );
}
