import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Briefcase, Database, ShieldAlert } from "lucide-react";
import api from "../api/client";
import RiskBadge from "../components/RiskBadge";

function KpiCard({ title, value, subtitle, icon: Icon, accent = "text-indigo-400" }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium uppercase tracking-wide text-slate-400">{title}</p>
        <Icon className={`h-5 w-5 ${accent}`} />
      </div>
      <p className="mt-3 text-3xl font-bold text-white">{value}</p>
      {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
    </div>
  );
}

export default function DashboardPage() {
  const [summary, setSummary] = useState(null);
  const [stats, setStats] = useState(null);
  const [alerts, setAlerts] = useState([]);

  useEffect(() => {
    Promise.all([
      api.get("/api/analytics/summary"),
      api.get("/api/transactions/statistics"),
      api.get("/api/fraud/alerts?limit=6"),
    ])
      .then(([sRes, stRes, aRes]) => {
        setSummary(sRes.data);
        setStats(stRes.data);
        setAlerts(aRes.data.items || []);
      })
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Overview Dashboard</h2>
        <p className="text-sm text-slate-400">
          Distinguishes historical labelled fraud in uploaded synthetic data from newly generated suspicious alerts.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Transactions Analysed"
          value={summary?.total_transactions ?? 0}
          subtitle="Total records scored in DB"
          icon={Database}
        />
        <KpiCard
          title="Historical Labelled Fraud"
          value={summary?.historical_labelled_fraud_count ?? 0}
          subtitle="From dataset isFraud column (evaluation only)"
          icon={ShieldAlert}
          accent="text-sky-400"
        />
        <KpiCard
          title="Generated Suspicious Alerts"
          value={summary?.current_suspicious_alerts ?? 0}
          subtitle="Hybrid Risk Engine Medium/High alerts"
          icon={AlertTriangle}
          accent="text-amber-400"
        />
        <KpiCard
          title="Open Investigations"
          value={summary?.open_investigations ?? 0}
          subtitle={`${summary?.high_risk_accounts ?? 0} elevated-risk accounts`}
          icon={Briefcase}
          accent="text-rose-400"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
          <h3 className="mb-4 text-sm font-semibold text-white">Transaction Volume by Type</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stats?.by_type || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="type" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} />
                <Tooltip
                  contentStyle={{ backgroundColor: "#0f172a", border: "1px solid #334155" }}
                />
                <Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
          <h3 className="mb-4 text-sm font-semibold text-white">Recent Suspicious Alerts</h3>
          {alerts.length === 0 ? (
            <p className="py-12 text-center text-sm text-slate-500">
              No alerts yet. Upload a PaySim-schema CSV on the Transactions page.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-slate-400">
                  <tr>
                    <th className="py-2">Transaction</th>
                    <th className="py-2">Amount</th>
                    <th className="py-2">Score</th>
                    <th className="py-2">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {alerts.map((a) => (
                    <tr key={a.id} className="hover:bg-slate-800/40">
                      <td className="py-2.5 font-mono text-slate-200">{a.transaction_id}</td>
                      <td className="py-2.5 text-slate-300">{a.amount.toLocaleString()}</td>
                      <td className="py-2.5 font-semibold text-white">{a.risk_score}</td>
                      <td className="py-2.5">
                        <RiskBadge category={a.risk_category} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
