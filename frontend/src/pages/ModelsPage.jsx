import { useEffect, useState } from "react";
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
import api from "../api/client";

const fmt = (v) => (v === null || v === undefined ? "N/A" : Number(v).toFixed(4));

export default function ModelsPage() {
  const [rows, setRows] = useState([]);

  useEffect(() => {
    api
      .get("/api/models/comparison")
      .then((res) => setRows(res.data.comparison || []))
      .catch(() => {});
  }, []);

  const chartData = rows.map((r) => ({
    name: `${r.model} (${r.run_id})`,
    val_pr_auc: r.val_metrics?.pr_auc ?? 0,
    val_f1: r.val_metrics?.f1 ?? 0,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Model Analytics</h2>
        <p className="text-sm text-slate-400">
          Live metrics loaded directly from saved model manifests. Accuracy is intentionally omitted as a primary metric due to extreme fraud class imbalance.
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
        <h3 className="mb-4 text-sm font-semibold text-white">Validation PR-AUC & F1 Comparison</h3>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
              <YAxis domain={[0, 1]} stroke="#94a3b8" fontSize={11} />
              <Tooltip contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #334155" }} />
              <Legend />
              <Bar dataKey="val_pr_auc" name="Val PR-AUC" fill="#6366f1" radius={[4, 4, 0, 0]} />
              <Bar dataKey="val_f1" name="Val F1" fill="#10b981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border border-slate-800 bg-slate-900">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-slate-800 text-slate-400">
            <tr>
              <th className="p-3">Run ID</th>
              <th className="p-3">Model</th>
              <th className="p-3">Type</th>
              <th className="p-3">Val PR-AUC</th>
              <th className="p-3">Val Precision</th>
              <th className="p-3">Val Recall</th>
              <th className="p-3">Val F1</th>
              <th className="p-3">Val FPR</th>
              <th className="p-3">Test PR-AUC</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {rows.map((r, i) => (
              <tr key={`${r.run_id}-${r.model}-${i}`} className="hover:bg-slate-800/40">
                <td className="p-3 font-mono text-slate-300">{r.run_id}</td>
                <td className="p-3 font-semibold text-white">{r.model}</td>
                <td className="p-3 uppercase text-indigo-300">{r.kind}</td>
                <td className="p-3">{fmt(r.val_metrics?.pr_auc)}</td>
                <td className="p-3">{fmt(r.val_metrics?.precision)}</td>
                <td className="p-3">{fmt(r.val_metrics?.recall)}</td>
                <td className="p-3">{fmt(r.val_metrics?.f1)}</td>
                <td className="p-3">{fmt(r.val_metrics?.false_positive_rate)}</td>
                <td className="p-3">{fmt(r.test_metrics?.pr_auc)}</td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={9} className="p-8 text-center text-slate-500">
                  No persisted model runs found under artifacts/.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
