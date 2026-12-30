import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  Briefcase,
  GitFork,
  MessageSquare,
  Send,
} from "lucide-react";
import api from "../api/client";
import ConfirmDialog from "../components/ConfirmDialog";
import RiskBadge from "../components/RiskBadge";
import StatusBadge from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";

const STATUSES = ["OPEN", "IN_REVIEW", "ESCALATED", "RESOLVED", "FALSE_POSITIVE"];
const CONFIRM_STATUSES = new Set(["ESCALATED", "RESOLVED", "FALSE_POSITIVE"]);

function formatTime(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

export default function InvestigationsPage() {
  const toast = useToast();
  const [cases, setCases] = useState([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [active, setActive] = useState(null);
  const [linkedAlert, setLinkedAlert] = useState(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [submittingNote, setSubmittingNote] = useState(false);
  const [pendingStatus, setPendingStatus] = useState(null);
  const [updatingStatus, setUpdatingStatus] = useState(false);

  const loadCases = useCallback(async () => {
    setLoadingList(true);
    setError("");
    const qs = statusFilter ? `?case_status=${encodeURIComponent(statusFilter)}` : "";
    try {
      const res = await api.get(`/api/investigations${qs}`);
      setCases(res.data.items || []);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load investigations.");
    } finally {
      setLoadingList(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    loadCases();
  }, [loadCases]);

  const selectCase = async (id) => {
    setLoadingDetail(true);
    setLinkedAlert(null);
    try {
      const res = await api.get(`/api/investigations/${encodeURIComponent(id)}`);
      setActive(res.data);
      if (res.data?.alert_id) {
        try {
          const alertRes = await api.get(
            `/api/fraud/alerts/${encodeURIComponent(res.data.alert_id)}`
          );
          setLinkedAlert(alertRes.data);
        } catch {
          setLinkedAlert(null);
        }
      }
    } catch (err) {
      toast.error(err.response?.data?.detail || "Could not load case details.");
    } finally {
      setLoadingDetail(false);
    }
  };

  const applyStatusChange = async (nextStatus) => {
    if (!active || !nextStatus) return;
    setUpdatingStatus(true);
    try {
      await api.patch(`/api/investigations/${encodeURIComponent(active.id)}`, {
        case_status: nextStatus,
      });
      toast.success(`Case status updated to ${nextStatus.replaceAll("_", " ")}.`);
      setPendingStatus(null);
      await selectCase(active.id);
      loadCases();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to update case status.");
    } finally {
      setUpdatingStatus(false);
    }
  };

  const handleStatusSelect = (nextStatus) => {
    if (!active || nextStatus === active.case_status) return;
    if (CONFIRM_STATUSES.has(nextStatus)) {
      setPendingStatus(nextStatus);
    } else {
      applyStatusChange(nextStatus);
    }
  };

  const submitNote = async (e) => {
    e.preventDefault();
    if (!active) return;
    const trimmed = note.trim();
    if (!trimmed) {
      toast.error("Enter a note before submitting.");
      return;
    }
    setSubmittingNote(true);
    try {
      await api.post(`/api/investigations/${encodeURIComponent(active.id)}/notes`, {
        note_body: trimmed,
      });
      setNote("");
      toast.success("Investigation note added.");
      await selectCase(active.id);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to save note.");
    } finally {
      setSubmittingNote(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">Investigations</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Human-in-the-loop case management, status tracking, and auditable analyst notes.
          </p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-2 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s.replaceAll("_", " ")}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="flex items-center gap-2.5 rounded-lg border border-red-500/35 bg-red-500/10 px-4 py-3 text-xs text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="flex flex-col rounded-xl border border-navy-800 bg-navy-900 p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Cases ({cases.length})
            </h3>
          </div>

          {loadingList ? (
            <div className="space-y-2">
              {[...Array(3)].map((_, i) => (
                <div key={i} className="h-16 animate-pulse rounded-lg bg-navy-850" />
              ))}
            </div>
          ) : cases.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center text-xs text-slate-500">
              <Briefcase className="mb-2 h-6 w-6 text-slate-600" />
              <p>No cases match this filter.</p>
              <Link to="/alerts" className="mt-2 font-medium text-blue-400 hover:text-blue-300">
                Triage Fraud Alerts
              </Link>
            </div>
          ) : (
            <div className="space-y-2">
              {cases.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => selectCase(c.id)}
                  className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                    active?.id === c.id
                      ? "border-blue-500/40 bg-blue-500/10"
                      : "border-navy-800 bg-navy-950 hover:border-navy-700 hover:bg-navy-850"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-medium text-slate-200">{c.id.slice(0, 8)}</span>
                    <StatusBadge status={c.case_status} />
                  </div>
                  <p className="mt-1.5 truncate text-slate-400">{c.summary || "No summary"}</p>
                  <p className="mt-1 text-[10px] text-slate-500">{formatTime(c.updated_at)}</p>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-navy-800 bg-navy-900 p-5 lg:col-span-2">
          {loadingDetail ? (
            <div className="space-y-3 py-6">
              <div className="h-7 w-48 animate-pulse rounded bg-navy-850" />
              <div className="h-24 animate-pulse rounded-lg bg-navy-850" />
              <div className="h-32 animate-pulse rounded-lg bg-navy-850" />
            </div>
          ) : !active ? (
            <div className="flex flex-col items-center justify-center py-20 text-center text-xs text-slate-500">
              <Briefcase className="mb-2 h-6 w-6 text-slate-600" />
              <p>Select a case from the list to inspect details and record notes.</p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-navy-800 pb-4">
                <div>
                  <div className="flex items-center gap-2.5">
                    <h3 className="font-mono text-base font-semibold text-white">
                      Case {active.id.slice(0, 8)}
                    </h3>
                    <StatusBadge status={active.case_status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-400">
                    {active.summary || "No case summary provided."}
                  </p>
                  <p className="mt-1 text-[11px] text-slate-500">
                    Updated: {formatTime(active.updated_at)}
                  </p>
                </div>

                <select
                  value={active.case_status}
                  disabled={updatingStatus}
                  onChange={(e) => handleStatusSelect(e.target.value)}
                  className="rounded-lg border border-navy-700 bg-navy-950 px-3 py-1.5 text-xs text-slate-200 focus:border-blue-500 focus:outline-none disabled:opacity-50"
                >
                  {STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s.replaceAll("_", " ")}
                    </option>
                  ))}
                </select>
              </div>

              {linkedAlert && (
                <div className="rounded-lg border border-navy-800 bg-navy-950 p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="text-[11px] uppercase tracking-wider text-slate-500">
                        Linked Alert
                      </span>
                      <span className="font-mono font-semibold text-white">
                        {linkedAlert.transaction_id}
                      </span>
                      <RiskBadge category={linkedAlert.risk_category} />
                    </div>
                    <span className="font-semibold text-white tabular-nums">
                      Score: {Number(linkedAlert.risk_score).toFixed(1)}
                    </span>
                  </div>
                  <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-slate-300">
                    <Link
                      to={`/network?account=${encodeURIComponent(linkedAlert.sender_account)}`}
                      className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300"
                    >
                      {linkedAlert.sender_account} <GitFork className="h-3 w-3" />
                    </Link>
                    <span className="text-slate-600">→</span>
                    <Link
                      to={`/network?account=${encodeURIComponent(linkedAlert.receiver_account)}`}
                      className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300"
                    >
                      {linkedAlert.receiver_account} <GitFork className="h-3 w-3" />
                    </Link>
                    <span className="text-slate-500">|</span>
                    <span className="tabular-nums">
                      Amount: {Number(linkedAlert.amount).toLocaleString()}
                    </span>
                  </div>
                  {(linkedAlert.reasons || []).length > 0 && (
                    <ul className="mt-2 space-y-1 text-[11px] text-amber-200/80">
                      {linkedAlert.reasons.map((r, i) => (
                        <li key={i}>• {r}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}

              <div className="space-y-2.5">
                <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  <MessageSquare className="h-3.5 w-3.5" />
                  Analyst Notes ({(active.notes || []).length})
                </h4>
                {(active.notes || []).length === 0 ? (
                  <p className="rounded-lg border border-navy-800 bg-navy-950 px-3 py-4 text-center text-xs text-slate-500">
                    No notes recorded yet.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {active.notes.map((n) => (
                      <div
                        key={n.id}
                        className="rounded-lg border border-navy-800 bg-navy-950 p-3 text-xs"
                      >
                        <p className="whitespace-pre-wrap text-slate-200">{n.note_body}</p>
                        <p className="mt-1.5 text-[10px] text-slate-500">
                          {formatTime(n.created_at)}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <form onSubmit={submitNote} className="flex gap-2 border-t border-navy-800 pt-4">
                <input
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  maxLength={5000}
                  disabled={submittingNote}
                  placeholder="Record analyst findings or next action..."
                  className="flex-1 rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none disabled:opacity-50"
                />
                <button
                  type="submit"
                  disabled={submittingNote}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50 transition"
                >
                  <Send className="h-3.5 w-3.5" />
                  {submittingNote ? "Saving..." : "Add Note"}
                </button>
              </form>
            </div>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(pendingStatus)}
        title="Confirm Status Change"
        message={
          pendingStatus && active
            ? `Change case ${active.id.slice(0, 8)} status to ${pendingStatus.replaceAll("_", " ")}? This also updates the linked fraud alert status.`
            : ""
        }
        confirmLabel="Update Status"
        variant={pendingStatus === "ESCALATED" ? "danger" : "warning"}
        busy={updatingStatus}
        onConfirm={() => applyStatusChange(pendingStatus)}
        onCancel={() => !updatingStatus && setPendingStatus(null)}
      />
    </div>
  );
}
