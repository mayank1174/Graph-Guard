import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertCircle, BarChart3, Info, RefreshCw } from "lucide-react";
import api from "../api/client";

const isNum = (v) => typeof v === "number" && Number.isFinite(v);
const fmt = (v) => (isNum(v) ? v.toFixed(4) : null);

function MetricCell({ value }) {
  const formatted = fmt(value);
  if (formatted === null) {
    return (
      <span
        className="inline-block rounded bg-navy-800 px-1.5 py-0.5 text-[10px] font-medium text-slate-500"
        title="Metric unavailable (e.g., single-class split)"
      >
        N/A
      </span>
    );
  }
  return <span className="font-mono text-slate-200 tabular-nums">{formatted}</span>;
}

export default function ModelsPage() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/api/models/comparison");
      setRows(res.data.comparison || []);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load model analytics.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const chartData = rows
    .filter((r) => isNum(r.val_metrics?.pr_auc) || isNum(r.val_metrics?.f1))
    .map((r) => ({
      name: `${r.model} (${r.run_id})`,
      val_pr_auc: isNum(r.val_metrics?.pr_auc) ? r.val_metrics.pr_auc : undefined,
      val_f1: isNum(r.val_metrics?.f1) ? r.val_metrics.f1 : undefined,
    }));

  const missingValCount = rows.filter(
    (r) => !isNum(r.val_metrics?.pr_auc) && !isNum(r.val_metrics?.f1)
  ).length;
  const missingTestCount = rows.filter((r) => !isNum(r.test_metrics?.pr_auc)).length;

  const bestPrAuc = rows.reduce((best, r) => {
    const v = r.val_metrics?.pr_auc;
    if (!isNum(v)) return best;
    return best === null || v > best ? v : best;
  }, null);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">Model Analytics</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Actual metrics from saved model manifests under <span className="font-mono">artifacts/</span>. Unavailable metrics are marked <span className="font-mono">N/A</span> instead of zero.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-800 hover:text-white disabled:opacity-50 transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-2.5 rounded-lg border border-red-500/35 bg-red-500/10 px-4 py-3 text-xs text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
          <p className="text-[11px] uppercase tracking-wider text-slate-400">Persisted Models</p>
          <p className="mt-2 text-2xl font-semibold text-white tabular-nums">
            {loading ? "—" : rows.length}
          </p>
          <p className="mt-1 text-xs text-slate-500">ML &amp; GNN checkpoints loaded</p>
        </div>
        <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
          <p className="text-[11px] uppercase tracking-wider text-slate-400">Best Val PR-AUC</p>
          <p className="mt-2 text-2xl font-semibold text-white tabular-nums">
            {loading ? "—" : bestPrAuc !== null ? bestPrAuc.toFixed(4) : "N/A"}
          </p>
          <p className="mt-1 text-xs text-slate-500">Primary imbalance-aware metric</p>
        </div>
        <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
          <p className="text-[11px] uppercase tracking-wider text-slate-400">Unavailable Test PR-AUC</p>
          <p className="mt-2 text-2xl font-semibold text-white tabular-nums">
            {loading ? "—" : missingTestCount}
          </p>
          <p className="mt-1 text-xs text-slate-500">Often due to 0 fraud rows in smoke splits</p>
        </div>
      </div>

      <div className="flex items-start gap-2.5 rounded-lg border border-blue-500/25 bg-blue-500/5 px-4 py-3 text-xs text-blue-200/85">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-400" />
        <p>
          Accuracy is intentionally omitted because fraud datasets are severely imbalanced. Metrics shown as <span className="font-mono text-slate-200">N/A</span> are genuinely absent from the manifest and excluded from charts.
          {missingValCount > 0 && ` (${missingValCount} model(s) currently lack validation PR-AUC and F1.)`}
        </p>
      </div>

      <div className="rounded-xl border border-navy-800 bg-navy-900 p-5">
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-white">Validation PR-AUC &amp; F1 Comparison</h3>
          <span className="text-[11px] text-slate-500">Models with numeric validation metrics only</span>
        </div>
        {loading ? (
          <div className="h-72 animate-pulse rounded-lg bg-navy-850" />
        ) : chartData.length === 0 ? (
          <div className="flex h-72 flex-col items-center justify-center text-center text-xs text-slate-500">
            <BarChart3 className="mb-2 h-6 w-6 text-slate-600" />
            <p>No models with numeric validation PR-AUC or F1 metrics are available yet.</p>
          </div>
        ) : (
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 12, left: -10, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#192338" vertical={false} />
                <XAxis dataKey="name" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis domain={[0, 1]} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                <Tooltip
                  cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
                  contentStyle={{
                    backgroundColor: "#0f1523",
                    border: "1px solid #243049",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar dataKey="val_pr_auc" name="Val PR-AUC" fill="#3b82f6" radius={[4, 4, 0, 0]} maxBarSize={48} />
                <Bar dataKey="val_f1" name="Val F1" fill="#10b981" radius={[4, 4, 0, 0]} maxBarSize={48} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      <div className="overflow-hidden rounded-xl border border-navy-800 bg-navy-900">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-navy-800 bg-navy-950/60 text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">Run ID</th>
                <th className="px-4 py-3 font-medium">Model</th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Val PR-AUC</th>
                <th className="px-4 py-3 font-medium">Val Prec.</th>
                <th className="px-4 py-3 font-medium">Val Recall</th>
                <th className="px-4 py-3 font-medium">Val F1</th>
                <th className="px-4 py-3 font-medium">Val FPR</th>
                <th className="px-4 py-3 font-medium">Test PR-AUC</th>
                <th className="px-4 py-3 font-medium">Test F1</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800/70">
              {loading ? (
                [...Array(3)].map((_, i) => (
                  <tr key={i}>
                    <td colSpan={10} className="px-4 py-3">
                      <div className="h-5 animate-pulse rounded bg-navy-850" />
                    </td>
                  </tr>
                ))
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={10} className="px-4 py-10 text-center text-xs text-slate-500">
                    No persisted model runs found under <span className="font-mono">artifacts/</span>.
                  </td>
                </tr>
              ) : (
                rows.map((r, i) => (
                  <tr key={`${r.run_id}-${r.model}-${i}`} className="hover:bg-navy-850/70 transition">
                    <td className="px-4 py-3 font-mono text-slate-300">{r.run_id}</td>
                    <td className="px-4 py-3 font-medium text-white">{r.model}</td>
                    <td className="px-4 py-3">
                      <span className="rounded bg-blue-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase text-blue-300">
                        {r.kind}
                      </span>
                    </td>
                    <td className="px-4 py-3"><MetricCell value={r.val_metrics?.pr_auc} /></td>
                    <td className="px-4 py-3"><MetricCell value={r.val_metrics?.precision} /></td>
                    <td className="px-4 py-3"><MetricCell value={r.val_metrics?.recall} /></td>
                    <td className="px-4 py-3"><MetricCell value={r.val_metrics?.f1} /></td>
                    <td className="px-4 py-3"><MetricCell value={r.val_metrics?.false_positive_rate} /></td>
                    <td className="px-4 py-3"><MetricCell value={r.test_metrics?.pr_auc} /></td>
                    <td className="px-4 py-3"><MetricCell value={r.test_metrics?.f1} /></td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
