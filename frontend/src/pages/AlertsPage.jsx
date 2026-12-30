import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Eye,
  GitFork,
  X,
} from "lucide-react";
import api from "../api/client";
import ConfirmDialog from "../components/ConfirmDialog";
import RiskBadge from "../components/RiskBadge";
import StatusBadge from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";

const PAGE_SIZE = 20;
const STATUS_OPTIONS = ["OPEN", "IN_REVIEW", "ESCALATED", "RESOLVED", "FALSE_POSITIVE"];

export default function AlertsPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const [alerts, setAlerts] = useState([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [riskFilter, setRiskFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedAlert, setSelectedAlert] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [confirmAlert, setConfirmAlert] = useState(null);
  const [creatingCase, setCreatingCase] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(offset),
    });
    if (riskFilter) params.set("risk_category", riskFilter);
    if (statusFilter) params.set("status", statusFilter);
    try {
      const res = await api.get(`/api/fraud/alerts?${params.toString()}`);
      setAlerts(res.data.items || []);
      setTotal(res.data.total || 0);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load fraud alerts.");
    } finally {
      setLoading(false);
    }
  }, [offset, riskFilter, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!selectedAlert) return;
    const onKeyDown = (e) => {
      if (e.key === "Escape") setSelectedAlert(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedAlert]);

  const inspectAlert = async (alertId) => {
    setDetailLoading(true);
    try {
      const res = await api.get(`/api/fraud/alerts/${encodeURIComponent(alertId)}`);
      setSelectedAlert(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Could not load alert details.");
    } finally {
      setDetailLoading(false);
    }
  };

  const confirmOpenCase = async () => {
    if (!confirmAlert) return;
    setCreatingCase(true);
    try {
      await api.post("/api/investigations", {
        alert_id: confirmAlert.id,
        summary: `Opened from Fraud Alerts triage (${confirmAlert.transaction_id}).`,
      });
      toast.success(`Investigation opened for ${confirmAlert.transaction_id}.`);
      setConfirmAlert(null);
      navigate("/investigations");
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to open investigation.");
    } finally {
      setCreatingCase(false);
    }
  };

  const startRow = total === 0 ? 0 : offset + 1;
  const endRow = Math.min(offset + alerts.length, total);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">Fraud Alerts</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Prioritized suspicious activity flagged by the hybrid risk engine for human analyst review.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-2 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Risk Tiers</option>
            <option value="High Risk">High Risk</option>
            <option value="Medium Risk">Medium Risk</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-2 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Statuses</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s.replaceAll("_", " ")}
              </option>
            ))}
          </select>
          <span className="text-xs text-slate-500 tabular-nums">{total.toLocaleString()} alerts</span>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2.5 rounded-lg border border-red-500/35 bg-red-500/10 px-4 py-3 text-xs text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-28 animate-pulse rounded-xl border border-navy-800 bg-navy-900" />
          ))}
        </div>
      ) : alerts.length === 0 ? (
        <div className="rounded-xl border border-navy-800 bg-navy-900 p-12 text-center text-xs text-slate-500">
          No fraud alerts match the current filter.
        </div>
      ) : (
        <div className="space-y-3">
          {alerts.map((a) => (
            <div
              key={a.id}
              className="rounded-xl border border-navy-800 bg-navy-900 p-5 transition hover:border-navy-700"
            >
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-semibold text-white">
                      {a.transaction_id}
                    </span>
                    <RiskBadge category={a.risk_category} />
                    <StatusBadge status={a.status} />
                  </div>
                  <p className="mt-1.5 text-xs text-slate-400">
                    <span className="font-mono text-slate-300">{a.sender_account}</span>
                    <span className="mx-1.5 text-slate-600">→</span>
                    <span className="font-mono text-slate-300">{a.receiver_account}</span>
                    <span className="mx-2 text-slate-700">|</span>
                    Amount:{" "}
                    <span className="font-medium text-slate-200 tabular-nums">
                      {Number(a.amount).toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </span>
                    <span className="mx-2 text-slate-700">|</span>
                    Method: <span className="text-slate-300">{a.detection_method}</span>
                  </p>
                  {(a.reasons || []).length > 0 && (
                    <ul className="mt-2.5 space-y-1 text-xs text-amber-200/85">
                      {a.reasons.map((r, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-amber-400" />
                          <span>{r}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="flex shrink-0 flex-col items-end gap-3">
                  <div className="text-right">
                    <p className="text-2xl font-semibold text-white tabular-nums">
                      {Number(a.risk_score).toFixed(1)}
                    </p>
                    <p className="text-[11px] text-slate-500">Risk Score</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => inspectAlert(a.id)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-950 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-navy-800 hover:text-white transition"
                    >
                      <Eye className="h-3.5 w-3.5" /> Details
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmAlert(a)}
                      className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-500 transition"
                    >
                      Open Case
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between rounded-xl border border-navy-800 bg-navy-900 px-4 py-3 text-xs text-slate-400">
          <span className="tabular-nums">
            Showing {startRow}–{endRow} of {total.toLocaleString()}
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={offset === 0 || loading}
              onClick={() => setOffset((o) => Math.max(0, o - PAGE_SIZE))}
              className="inline-flex items-center gap-1 rounded-md border border-navy-700 bg-navy-950 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-navy-800 disabled:opacity-40 transition"
            >
              <ChevronLeft className="h-3.5 w-3.5" /> Prev
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total || loading}
              onClick={() => setOffset((o) => o + PAGE_SIZE)}
              className="inline-flex items-center gap-1 rounded-md border border-navy-700 bg-navy-950 px-2.5 py-1.5 text-xs text-slate-300 hover:bg-navy-800 disabled:opacity-40 transition"
            >
              Next <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {detailLoading && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="rounded-lg border border-navy-700 bg-navy-900 px-4 py-3 text-xs text-slate-300">
            Loading alert details…
          </div>
        </div>
      )}

      {selectedAlert && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-[1px]"
          onClick={() => setSelectedAlert(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-xl border border-navy-700 bg-navy-900 p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-navy-800 pb-4">
              <div>
                <p className="text-[11px] uppercase tracking-wider text-slate-500">Alert Details</p>
                <h3 className="mt-0.5 font-mono text-base font-semibold text-white">
                  {selectedAlert.transaction_id}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedAlert(null)}
                className="rounded-md p-1 text-slate-400 hover:bg-navy-800 hover:text-white"
                aria-label="Close alert detail"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <span className="text-3xl font-semibold text-white tabular-nums">
                {Number(selectedAlert.risk_score).toFixed(1)}
              </span>
              <RiskBadge category={selectedAlert.risk_category} />
              <StatusBadge status={selectedAlert.status} />
            </div>

            <div className="mt-4 grid gap-2 rounded-lg border border-navy-800 bg-navy-950 p-3.5 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-400">Sender</span>
                <Link
                  to={`/network?account=${encodeURIComponent(selectedAlert.sender_account)}`}
                  className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300"
                >
                  {selectedAlert.sender_account} <GitFork className="h-3 w-3" />
                </Link>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Receiver</span>
                <Link
                  to={`/network?account=${encodeURIComponent(selectedAlert.receiver_account)}`}
                  className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300"
                >
                  {selectedAlert.receiver_account} <GitFork className="h-3 w-3" />
                </Link>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Amount</span>
                <span className="font-mono text-slate-200 tabular-nums">
                  {Number(selectedAlert.amount).toLocaleString()}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Created</span>
                <span className="text-slate-300">
                  {new Date(selectedAlert.created_at).toLocaleString()}
                </span>
              </div>
            </div>

            <div className="mt-4">
              <p className="mb-2 text-xs font-semibold text-slate-200">Flagged Reasons</p>
              <ul className="space-y-1.5 text-xs text-amber-200/85">
                {(selectedAlert.reasons || []).map((r, i) => (
                  <li
                    key={i}
                    className="rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-2"
                  >
                    {r}
                  </li>
                ))}
                {(selectedAlert.reasons || []).length === 0 && (
                  <li className="text-slate-500">No explicit reasons recorded.</li>
                )}
              </ul>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSelectedAlert(null)}
                className="rounded-lg border border-navy-700 bg-navy-950 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-navy-800"
              >
                Close
              </button>
              <button
                type="button"
                onClick={() => {
                  const target = selectedAlert;
                  setSelectedAlert(null);
                  setConfirmAlert(target);
                }}
                className="rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500"
              >
                Open Investigation
              </button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(confirmAlert)}
        title="Open Investigation Case"
        message={
          confirmAlert
            ? `Create a new investigation case for alert ${confirmAlert.transaction_id} (${confirmAlert.risk_category}, score ${Number(confirmAlert.risk_score).toFixed(1)})? This will set the alert status to IN REVIEW.`
            : ""
        }
        confirmLabel="Open Case"
        busy={creatingCase}
        onConfirm={confirmOpenCase}
        onCancel={() => !creatingCase && setConfirmAlert(null)}
      />
    </div>
  );
}
