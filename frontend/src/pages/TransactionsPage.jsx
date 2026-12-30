import { useEffect, useState } from "react";
import { Upload, X } from "lucide-react";
import api from "../api/client";
import RiskBadge from "../components/RiskBadge";

export default function TransactionsPage() {
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);

  const load = () => {
    const params = new URLSearchParams({ limit: "50", sort_by: "risk_score", sort_dir: "desc" });
    if (search.trim()) params.set("search", search.trim());
    if (riskFilter) params.set("risk_category", riskFilter);
    api
      .get(`/api/transactions?${params.toString()}`)
      .then((res) => {
        setItems(res.data.items || []);
        setTotal(res.data.total || 0);
      })
      .catch(() => {});
  };

  useEffect(load, [riskFilter]);

  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError("");
    setUploadResult(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.post("/api/transactions/upload", formData);
      setUploadResult(res.data);
      load();
    } catch (err) {
      setError(err.response?.data?.detail || "CSV upload failed.");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const openDetail = async (txId) => {
    const res = await api.get(`/api/transactions/${txId}`);
    setSelected(res.data);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Transaction Explorer</h2>
          <p className="text-sm text-slate-400">
            Upload PaySim-schema CSV files, review validation results, and inspect risk breakdowns.
          </p>
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500 transition">
          <Upload className="h-4 w-4" />
          {uploading ? "Uploading & Scoring..." : "Upload CSV"}
          <input type="file" accept=".csv" className="hidden" onChange={handleUpload} disabled={uploading} />
        </label>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      {uploadResult && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-4 text-xs text-emerald-200">
          Processed <strong>{uploadResult.scored_rows}</strong> valid transactions (
          {uploadResult.validation?.rejected_rows ?? 0} rejected), generated{" "}
          <strong>{uploadResult.alerts_generated}</strong> suspicious alerts.
        </div>
      )}

      <div className="flex flex-wrap gap-3">
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && load()}
          placeholder="Search TX ID or account..."
          className="w-64 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
        />
        <select
          value={riskFilter}
          onChange={(e) => setRiskFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
        >
          <option value="">All Risk Tiers</option>
          <option value="High Risk">High Risk</option>
          <option value="Medium Risk">Medium Risk</option>
          <option value="Low Risk">Low Risk</option>
        </select>
        <button
          onClick={load}
          className="rounded-lg border border-slate-700 bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700"
        >
          Apply
        </button>
        <span className="self-center text-xs text-slate-500">{total} total records</span>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-slate-400">
            <tr>
              <th className="p-3">TX ID</th>
              <th className="p-3">Step</th>
              <th className="p-3">Type</th>
              <th className="p-3">Sender</th>
              <th className="p-3">Receiver</th>
              <th className="p-3">Amount</th>
              <th className="p-3">Risk Score (0-100)</th>
              <th className="p-3">Tier</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {items.map((tx) => (
              <tr
                key={tx.transaction_id}
                onClick={() => openDetail(tx.transaction_id)}
                className="cursor-pointer hover:bg-slate-800/50"
              >
                <td className="p-3 font-mono text-indigo-300">{tx.transaction_id}</td>
                <td className="p-3 text-slate-300">{tx.step}</td>
                <td className="p-3 text-slate-300">{tx.tx_type}</td>
                <td className="p-3 font-mono text-slate-300">{tx.sender_id}</td>
                <td className="p-3 font-mono text-slate-300">{tx.receiver_id}</td>
                <td className="p-3 text-slate-200">{tx.amount.toLocaleString()}</td>
                <td className="p-3 font-semibold text-white">{tx.risk_score}</td>
                <td className="p-3">
                  <RiskBadge category={tx.risk_category} />
                </td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr>
                <td colSpan={8} className="p-8 text-center text-slate-500">
                  No transactions found. Upload a CSV to start analyzing.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-lg rounded-2xl border border-slate-700 bg-slate-900 p-6">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="font-mono text-lg font-bold text-white">{selected.transaction_id}</h3>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="mb-4 flex items-center gap-3">
              <span className="text-3xl font-bold text-white">{selected.risk_score}</span>
              <span className="text-xs text-slate-400">/ 100 composite score</span>
              <RiskBadge category={selected.risk_category} />
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg bg-slate-950 p-3">ML (T): {selected.ml_score.toFixed(4)}</div>
              <div className="rounded-lg bg-slate-950 p-3">GNN (G): {selected.gnn_score.toFixed(4)}</div>
              <div className="rounded-lg bg-slate-950 p-3">Graph (N): {selected.graph_score.toFixed(4)}</div>
              <div className="rounded-lg bg-slate-950 p-3">Rules (B): {selected.rule_score.toFixed(4)}</div>
            </div>
            <div className="mt-4">
              <p className="mb-2 text-xs font-semibold text-slate-300">Triggered Rules</p>
              <ul className="space-y-1 text-xs text-slate-400">
                {(selected.explanation_json?.triggered_rules || []).map((r) => (
                  <li key={r.code}>
                    <span className="font-mono text-amber-300">{r.code}</span>: {r.reason}
                  </li>
                ))}
                {(selected.explanation_json?.triggered_rules || []).length === 0 && (
                  <li>No rule heuristics triggered.</li>
                )}
              </ul>
            </div>
            <p className="mt-4 text-[11px] text-slate-500">
              Composite risk score is not a calibrated fraud probability.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
