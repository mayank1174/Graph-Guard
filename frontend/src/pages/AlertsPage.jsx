import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../api/client";
import RiskBadge from "../components/RiskBadge";

export default function AlertsPage() {
  const [alerts, setAlerts] = useState([]);
  const [filter, setFilter] = useState("");
  const navigate = useNavigate();

  const load = () => {
    const qs = filter ? `?risk_category=${encodeURIComponent(filter)}` : "";
    api
      .get(`/api/fraud/alerts${qs}`)
      .then((res) => setAlerts(res.data.items || []))
      .catch(() => {});
  };

  useEffect(load, [filter]);

  const openCase = async (alertId) => {
    await api.post("/api/investigations", {
      alert_id: alertId,
      summary: "Opened from Fraud Alerts triage queue.",
    });
    navigate("/investigations");
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Fraud Alerts</h2>
          <p className="text-sm text-slate-400">
            Prioritized suspicious activity requiring human analyst review.
          </p>
        </div>
        <select
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
        >
          <option value="">All Tiers</option>
          <option value="High Risk">High Risk</option>
          <option value="Medium Risk">Medium Risk</option>
        </select>
      </div>

      <div className="space-y-3">
        {alerts.map((a) => (
          <div key={a.id} className="rounded-xl border border-slate-800 bg-slate-900 p-5">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-3">
                  <span className="font-mono text-sm font-bold text-white">{a.transaction_id}</span>
                  <RiskBadge category={a.risk_category} />
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] text-slate-300">
                    {a.status}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {a.sender_account} → {a.receiver_account} · Amount:{" "}
                  <span className="text-slate-200">{a.amount.toLocaleString()}</span> · Method:{" "}
                  {a.detection_method}
                </p>
                <ul className="mt-2 list-disc pl-5 text-xs text-amber-200/80 space-y-0.5">
                  {(a.reasons || []).map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              </div>
              <div className="text-right">
                <p className="text-2xl font-bold text-white">{a.risk_score}</p>
                <p className="text-[11px] text-slate-500">Risk Score</p>
                <button
                  onClick={() => openCase(a.id)}
                  className="mt-3 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
                >
                  Open Investigation
                </button>
              </div>
            </div>
          </div>
        ))}
        {alerts.length === 0 && (
          <p className="rounded-xl border border-slate-800 bg-slate-900 p-10 text-center text-sm text-slate-500">
            No alerts match the current filter.
          </p>
        )}
      </div>
    </div>
  );
}
