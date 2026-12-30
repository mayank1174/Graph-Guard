import { useEffect, useState } from "react";
import api from "../api/client";

const STATUSES = ["OPEN", "IN_REVIEW", "ESCALATED", "RESOLVED", "FALSE_POSITIVE"];

export default function InvestigationsPage() {
  const [cases, setCases] = useState([]);
  const [active, setActive] = useState(null);
  const [note, setNote] = useState("");

  const loadCases = () => {
    api
      .get("/api/investigations")
      .then((res) => setCases(res.data.items || []))
      .catch(() => {});
  };

  useEffect(loadCases, []);

  const selectCase = async (id) => {
    const res = await api.get(`/api/investigations/${id}`);
    setActive(res.data);
  };

  const updateStatus = async (status) => {
    if (!active) return;
    await api.patch(`/api/investigations/${active.id}`, { case_status: status });
    await selectCase(active.id);
    loadCases();
  };

  const submitNote = async (e) => {
    e.preventDefault();
    if (!active || !note.trim()) return;
    await api.post(`/api/investigations/${active.id}/notes`, { note_body: note.trim() });
    setNote("");
    await selectCase(active.id);
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Investigation Centre</h2>
        <p className="text-sm text-slate-400">
          Human-in-the-loop case review, status tracking, and auditable analyst notes.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2 rounded-xl border border-slate-800 bg-slate-900 p-4">
          <h3 className="mb-2 text-sm font-semibold text-white">Cases ({cases.length})</h3>
          {cases.map((c) => (
            <button
              key={c.id}
              onClick={() => selectCase(c.id)}
              className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                active?.id === c.id
                  ? "border-indigo-500/50 bg-indigo-600/15"
                  : "border-slate-800 bg-slate-950/60 hover:bg-slate-800/60"
              }`}
            >
              <div className="flex justify-between">
                <span className="font-mono text-slate-200">{c.id.slice(0, 8)}</span>
                <span className="rounded bg-slate-800 px-2 py-0.5 text-[10px] text-indigo-300">
                  {c.case_status}
                </span>
              </div>
              <p className="mt-1 truncate text-slate-400">{c.summary || "No summary"}</p>
            </button>
          ))}
          {cases.length === 0 && (
            <p className="py-6 text-center text-xs text-slate-500">
              Open an investigation from the Fraud Alerts page.
            </p>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900 p-5 lg:col-span-2">
          {!active ? (
            <p className="py-16 text-center text-sm text-slate-500">
              Select a case to view details and record notes.
            </p>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-mono text-lg font-bold text-white">Case {active.id.slice(0, 8)}</h3>
                  <p className="text-xs text-slate-400">Alert ID: {active.alert_id}</p>
                </div>
                <select
                  value={active.case_status}
                  onChange={(e) => updateStatus(e.target.value)}
                  className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-white"
                >
                  {STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  Analyst Notes
                </h4>
                {(active.notes || []).map((n) => (
                  <div key={n.id} className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs">
                    <p className="text-slate-200">{n.note_body}</p>
                    <p className="mt-1 text-[10px] text-slate-500">{n.created_at}</p>
                  </div>
                ))}
                {(active.notes || []).length === 0 && (
                  <p className="text-xs text-slate-500">No notes added yet.</p>
                )}
              </div>

              <form onSubmit={submitNote} className="flex gap-2">
                <input
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Add investigation note..."
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
                <button
                  type="submit"
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
                >
                  Add Note
                </button>
              </form>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
