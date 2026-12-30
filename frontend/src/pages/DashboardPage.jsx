import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Briefcase,
  Database,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import api from "../api/client";
import RiskBadge from "../components/RiskBadge";
import StatusBadge from "../components/StatusBadge";

function KpiCard({ title, value, subtitle, icon: Icon, iconWrap, loading }) {
  return (
    <div className="rounded-xl border border-navy-800 bg-navy-900 p-5 transition hover:border-navy-700">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-wider text-slate-400">{title}</p>
          {loading ? (
            <div className="mt-3 h-8 w-20 animate-pulse rounded-md bg-navy-800" />
          ) : (
            <p className="mt-2.5 text-2xl font-semibold tracking-tight text-white tabular-nums">
              {Number(value ?? 0).toLocaleString()}
            </p>
          )}
        </div>
        <div className={`rounded-lg border p-2 ${iconWrap}`}>
          <Icon className="h-4 w-4" />
        </div>
      </div>
      {subtitle && <p className="mt-2 text-xs text-slate-500">{subtitle}</p>}
    </div>
  );
}

const PIE_COLORS = {
  "High Risk": "#ef4444",
  "Medium Risk": "#f59e0b",
  "Low Risk": "#10b981",
};

export default function DashboardPage() {
  const [summary, setSummary] = useState(null);
  const [stats, setStats] = useState(null);
  const [fraudSummary, setFraudSummary] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [recentTx, setRecentTx] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [sRes, stRes, fRes, aRes, tRes] = await Promise.all([
        api.get("/api/analytics/summary"),
        api.get("/api/transactions/statistics"),
        api.get("/api/fraud/summary"),
        api.get("/api/fraud/alerts?limit=6"),
        api.get("/api/transactions?limit=6&sort_by=risk_score&sort_dir=desc"),
      ]);
      setSummary(sRes.data);
      setStats(stRes.data);
      setFraudSummary(fRes.data);
      setAlerts(aRes.data.items || []);
      setRecentTx(tRes.data.items || []);
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Failed to load dashboard metrics. Verify the backend server is running."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const alertBreakdownData = Object.entries(fraudSummary?.by_risk_category || {}).map(
    ([name, value]) => ({ name, value })
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">Overview Dashboard</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Live summary separating historical dataset fraud labels from newly generated hybrid alerts.
          </p>
        </div>
        <button
          type="button"
          onClick={loadData}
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

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Transactions Analysed"
          value={summary?.total_transactions}
          subtitle={
            stats?.total_volume
              ? `Total volume: ${Number(stats.total_volume).toLocaleString(undefined, { maximumFractionDigits: 0 })}`
              : "Total records scored in DB"
          }
          icon={Database}
          iconWrap="border-blue-500/25 bg-blue-500/10 text-blue-400"
          loading={loading}
        />
        <KpiCard
          title="Historical Labelled Fraud"
          value={summary?.historical_labelled_fraud_count}
          subtitle="From dataset isFraud column (evaluation only)"
          icon={ShieldAlert}
          iconWrap="border-sky-500/25 bg-sky-500/10 text-sky-400"
          loading={loading}
        />
        <KpiCard
          title="Generated Alerts"
          value={summary?.current_suspicious_alerts}
          subtitle="Hybrid Risk Engine Medium/High alerts"
          icon={AlertTriangle}
          iconWrap="border-amber-500/25 bg-amber-500/10 text-amber-400"
          loading={loading}
        />
        <KpiCard
          title="Open Investigations"
          value={summary?.open_investigations}
          subtitle={`${summary?.high_risk_accounts ?? 0} elevated-risk accounts`}
          icon={Briefcase}
          iconWrap="border-red-500/25 bg-red-500/10 text-red-400"
          loading={loading}
        />
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="rounded-xl border border-navy-800 bg-navy-900 p-5 lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Transaction Volume by Type</h3>
            <span className="text-[11px] text-slate-500">Count of scored transactions</span>
          </div>
          {loading ? (
            <div className="h-64 animate-pulse rounded-lg bg-navy-850" />
          ) : (stats?.by_type || []).length === 0 ? (
            <div className="flex h-64 flex-col items-center justify-center text-center text-xs text-slate-500">
              <Database className="mb-2 h-6 w-6 text-slate-600" />
              <p>No transactions loaded yet.</p>
              <Link to="/transactions" className="mt-2 font-medium text-blue-400 hover:text-blue-300">
                Upload a CSV on Transactions
              </Link>
            </div>
          ) : (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stats.by_type} margin={{ top: 4, right: 8, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#192338" vertical={false} />
                  <XAxis dataKey="type" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <Tooltip
                    cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
                    contentStyle={{
                      backgroundColor: "#0f1523",
                      border: "1px solid #243049",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                    itemStyle={{ color: "#e2e8f0" }}
                    labelStyle={{ color: "#94a3b8", marginBottom: "2px" }}
                  />
                  <Bar dataKey="count" name="Transactions" fill="#3b82f6" radius={[4, 4, 0, 0]} maxBarSize={56} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-navy-800 bg-navy-900 p-5">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Alert Risk Mix</h3>
            <span className="text-[11px] text-slate-500 tabular-nums">
              {fraudSummary?.total_generated_alerts ?? 0} total
            </span>
          </div>
          {loading ? (
            <div className="h-64 animate-pulse rounded-lg bg-navy-850" />
          ) : alertBreakdownData.length === 0 ? (
            <div className="flex h-64 items-center justify-center text-center text-xs text-slate-500">
              No generated alerts yet.
            </div>
          ) : (
            <div className="flex h-64 flex-col justify-between">
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={alertBreakdownData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={48}
                      outerRadius={70}
                      paddingAngle={3}
                      stroke="none"
                    >
                      {alertBreakdownData.map((entry) => (
                        <Cell key={entry.name} fill={PIE_COLORS[entry.name] || "#3b82f6"} />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f1523",
                        border: "1px solid #243049",
                        borderRadius: "8px",
                        fontSize: "12px",
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="space-y-1.5 border-t border-navy-800 pt-3">
                {alertBreakdownData.map((entry) => (
                  <div key={entry.name} className="flex items-center justify-between text-xs">
                    <span className="flex items-center gap-2 text-slate-300">
                      <span
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: PIE_COLORS[entry.name] || "#3b82f6" }}
                      />
                      {entry.name}
                    </span>
                    <span className="font-medium text-white tabular-nums">{entry.value}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <div className="rounded-xl border border-navy-800 bg-navy-900 p-5">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Recent Suspicious Alerts</h3>
            <Link
              to="/alerts"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              View all <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {loading ? (
            <div className="space-y-2">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="h-9 animate-pulse rounded bg-navy-850" />
              ))}
            </div>
          ) : alerts.length === 0 ? (
            <p className="py-10 text-center text-xs text-slate-500">
              No alerts yet. Upload a PaySim-schema CSV on the Transactions page.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-navy-800 text-[11px] uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="pb-2.5 pr-3 font-medium">Transaction</th>
                    <th className="pb-2.5 pr-3 font-medium">Amount</th>
                    <th className="pb-2.5 pr-3 font-medium">Score</th>
                    <th className="pb-2.5 pr-3 font-medium">Risk</th>
                    <th className="pb-2.5 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800/70">
                  {alerts.map((a) => (
                    <tr key={a.id} className="hover:bg-navy-850/70 transition">
                      <td className="py-2.5 pr-3 font-mono text-slate-200">{a.transaction_id}</td>
                      <td className="py-2.5 pr-3 text-slate-300 tabular-nums">
                        {Number(a.amount).toLocaleString(undefined, { maximumFractionDigits: 2 })}
                      </td>
                      <td className="py-2.5 pr-3 font-semibold text-white tabular-nums">
                        {Number(a.risk_score).toFixed(1)}
                      </td>
                      <td className="py-2.5 pr-3">
                        <RiskBadge category={a.risk_category} />
                      </td>
                      <td className="py-2.5">
                        <StatusBadge status={a.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-navy-800 bg-navy-900 p-5">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Highest-Risk Transactions</h3>
            <Link
              to="/transactions"
              className="inline-flex items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300"
            >
              Explore <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {loading ? (
            <div className="space-y-2">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="h-9 animate-pulse rounded bg-navy-850" />
              ))}
            </div>
          ) : recentTx.length === 0 ? (
            <p className="py-10 text-center text-xs text-slate-500">
              No scored transactions found.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-navy-800 text-[11px] uppercase tracking-wider text-slate-500">
                  <tr>
                    <th className="pb-2.5 pr-3 font-medium">TX ID</th>
                    <th className="pb-2.5 pr-3 font-medium">Type</th>
                    <th className="pb-2.5 pr-3 font-medium">Amount</th>
                    <th className="pb-2.5 pr-3 font-medium">Score</th>
                    <th className="pb-2.5 font-medium">Tier</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800/70">
                  {recentTx.map((tx) => (
                    <tr key={tx.transaction_id} className="hover:bg-navy-850/70 transition">
                      <td className="py-2.5 pr-3 font-mono text-blue-300">{tx.transaction_id}</td>
                      <td className="py-2.5 pr-3 text-slate-300">{tx.tx_type}</td>
                      <td className="py-2.5 pr-3 text-slate-300 tabular-nums">
                        {Number(tx.amount).toLocaleString(undefined, { maximumFractionDigits: 2 })}
                      </td>
                      <td className="py-2.5 pr-3 font-semibold text-white tabular-nums">
                        {Number(tx.risk_score).toFixed(1)}
                      </td>
                      <td className="py-2.5">
                        <RiskBadge category={tx.risk_category} />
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
