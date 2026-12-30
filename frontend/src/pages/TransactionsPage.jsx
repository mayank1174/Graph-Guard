import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  GitFork,
  Search,
  Upload,
  X,
} from "lucide-react";
import api from "../api/client";
import RiskBadge from "../components/RiskBadge";
import { useToast } from "../context/ToastContext";

const PAGE_SIZE = 25;
const TX_TYPES = ["PAYMENT", "TRANSFER", "CASH_OUT", "DEBIT", "CASH_IN"];

function ScoreBar({ label, value }) {
  const num = Number(value ?? 0);
  const pct = Math.max(0, Math.min(100, num * 100));
  const color =
    num >= 0.7 ? "bg-red-500" : num >= 0.4 ? "bg-amber-500" : "bg-blue-500";
  return (
    <div className="rounded-lg border border-navy-800 bg-navy-950 p-3">
      <div className="flex items-center justify-between text-[11px]">
        <span className="text-slate-400">{label}</span>
        <span className="font-mono font-medium text-slate-200 tabular-nums">{num.toFixed(4)}</span>
      </div>
      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-navy-800">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export default function TransactionsPage() {
  const toast = useToast();
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const [appliedSearch, setAppliedSearch] = useState("");
  const [txType, setTxType] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [sortBy, setSortBy] = useState("risk_score");
  const [sortDir, setSortDir] = useState("desc");
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadResult, setUploadResult] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(offset),
      sort_by: sortBy,
      sort_dir: sortDir,
    });
    if (appliedSearch.trim()) params.set("search", appliedSearch.trim());
    if (txType) params.set("tx_type", txType);
    if (riskFilter) params.set("risk_category", riskFilter);
    try {
      const res = await api.get(`/api/transactions?${params.toString()}`);
      setItems(res.data.items || []);
      setTotal(res.data.total || 0);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load transactions.");
    } finally {
      setLoading(false);
    }
  }, [offset, appliedSearch, txType, riskFilter, sortBy, sortDir]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!selected) return;
    const onKeyDown = (e) => {
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selected]);

  const applySearch = (e) => {
    if (e) e.preventDefault();
    setOffset(0);
    setAppliedSearch(search);
  };

  const toggleSort = (col) => {
    setOffset(0);
    if (sortBy === col) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortBy(col);
      setSortDir("desc");
    }
  };

  const resetFilters = () => {
    setSearch("");
    setAppliedSearch("");
    setTxType("");
    setRiskFilter("");
    setSortBy("risk_score");
    setSortDir("desc");
    setOffset(0);
  };

  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      const msg = "Only .csv files are accepted.";
      setError(msg);
      toast.error(msg);
      e.target.value = "";
      return;
    }
    setUploading(true);
    setError("");
    setUploadResult(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const res = await api.post("/api/transactions/upload", formData);
      setUploadResult(res.data);
      setOffset(0);
      toast.success(
        `Scored ${res.data.scored_rows} transactions (${res.data.alerts_generated} alerts generated).`
      );
      load();
    } catch (err) {
      const msg = err.response?.data?.detail || "CSV upload failed.";
      setError(msg);
      toast.error(msg);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const openDetail = async (txId) => {
    setDetailLoading(true);
    try {
      const res = await api.get(`/api/transactions/${encodeURIComponent(txId)}`);
      setSelected(res.data);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Could not load transaction details.");
    } finally {
      setDetailLoading(false);
    }
  };

  const hasFilters = Boolean(appliedSearch.trim() || txType || riskFilter);
  const startRow = total === 0 ? 0 : offset + 1;
  const endRow = Math.min(offset + items.length, total);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-white">Transactions</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Upload PaySim-schema CSV files, filter scored records, and inspect hybrid risk breakdowns.
          </p>
        </div>

        <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-blue-500 transition">
          <Upload className="h-3.5 w-3.5" />
          {uploading ? "Uploading & Scoring..." : "Upload CSV"}
          <input
            type="file"
            accept=".csv"
            className="hidden"
            onChange={handleUpload}
            disabled={uploading}
          />
        </label>
      </div>

      {error && (
        <div className="flex items-center gap-2.5 rounded-lg border border-red-500/35 bg-red-500/10 px-4 py-3 text-xs text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {uploadResult && (
        <div className="flex items-start justify-between gap-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-200">
          <div>
            Processed <strong>{uploadResult.scored_rows}</strong> valid transactions (
            {uploadResult.validation?.rejected_rows ?? 0} rejected), generated{" "}
            <strong>{uploadResult.alerts_generated}</strong> suspicious alerts.
          </div>
          <button
            type="button"
            onClick={() => setUploadResult(null)}
            className="text-emerald-300/70 hover:text-emerald-200"
            aria-label="Dismiss upload summary"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      <div className="rounded-xl border border-navy-800 bg-navy-900 p-4">
        <form onSubmit={applySearch} className="flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[220px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search TX ID or account..."
              className="w-full rounded-lg border border-navy-700 bg-navy-950 py-2 pl-8 pr-3 text-xs text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>

          <select
            value={txType}
            onChange={(e) => {
              setTxType(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Types</option>
            {TX_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>

          <select
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setOffset(0);
            }}
            className="rounded-lg border border-navy-700 bg-navy-950 px-3 py-2 text-xs text-slate-200 focus:border-blue-500 focus:outline-none"
          >
            <option value="">All Risk Tiers</option>
            <option value="High Risk">High Risk</option>
            <option value="Medium Risk">Medium Risk</option>
            <option value="Low Risk">Low Risk</option>
          </select>

          <button
            type="submit"
            className="rounded-lg border border-navy-700 bg-navy-850 px-3.5 py-2 text-xs font-medium text-slate-200 hover:bg-navy-800 transition"
          >
            Search
          </button>

          {hasFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="rounded-lg px-2.5 py-2 text-xs text-slate-400 hover:text-white transition"
            >
              Clear filters
            </button>
          )}

          <span className="ml-auto text-xs text-slate-500 tabular-nums">
            {total.toLocaleString()} records
          </span>
        </form>
      </div>

      <div className="overflow-hidden rounded-xl border border-navy-800 bg-navy-900">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-navy-800 bg-navy-950/60 text-[11px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3 font-medium">TX ID</th>
                <th className="px-4 py-3 font-medium">
                  <button
                    type="button"
                    onClick={() => toggleSort("step")}
                    className="inline-flex items-center gap-1 hover:text-white"
                  >
                    Step <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Sender</th>
                <th className="px-4 py-3 font-medium">Receiver</th>
                <th className="px-4 py-3 font-medium">
                  <button
                    type="button"
                    onClick={() => toggleSort("amount")}
                    className="inline-flex items-center gap-1 hover:text-white"
                  >
                    Amount <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 font-medium">
                  <button
                    type="button"
                    onClick={() => toggleSort("risk_score")}
                    className="inline-flex items-center gap-1 hover:text-white"
                  >
                    Score <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-4 py-3 font-medium">Risk Tier</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800/70">
              {loading ? (
                [...Array(6)].map((_, i) => (
                  <tr key={i}>
                    <td colSpan={8} className="px-4 py-3">
                      <div className="h-5 animate-pulse rounded bg-navy-850" />
                    </td>
                  </tr>
                ))
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-xs text-slate-500">
                    {hasFilters
                      ? "No transactions match the current search or filters."
                      : "No transactions found. Upload a PaySim-schema CSV to begin."}
                  </td>
                </tr>
              ) : (
                items.map((tx) => (
                  <tr
                    key={tx.transaction_id}
                    onClick={() => openDetail(tx.transaction_id)}
                    className="cursor-pointer transition hover:bg-navy-850/80"
                  >
                    <td className="px-4 py-3 font-mono text-blue-300">{tx.transaction_id}</td>
                    <td className="px-4 py-3 text-slate-300 tabular-nums">{tx.step}</td>
                    <td className="px-4 py-3">
                      <span className="rounded bg-navy-800 px-2 py-0.5 text-[11px] text-slate-300">
                        {tx.tx_type}
                      </span>
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-300">{tx.sender_id}</td>
                    <td className="px-4 py-3 font-mono text-slate-300">{tx.receiver_id}</td>
                    <td className="px-4 py-3 text-slate-200 tabular-nums">
                      {Number(tx.amount).toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </td>
                    <td className="px-4 py-3 font-semibold text-white tabular-nums">
                      {Number(tx.risk_score).toFixed(1)}
                    </td>
                    <td className="px-4 py-3">
                      <RiskBadge category={tx.risk_category} />
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-navy-800 px-4 py-3 text-xs text-slate-400">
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
      </div>

      {detailLoading && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="rounded-lg border border-navy-700 bg-navy-900 px-4 py-3 text-xs text-slate-300">
            Loading transaction details…
          </div>
        </div>
      )}

      {selected && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-[1px]"
          onClick={() => setSelected(null)}
        >
          <div
            className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-navy-700 bg-navy-900 p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-navy-800 pb-4">
              <div>
                <p className="text-[11px] uppercase tracking-wider text-slate-500">
                  Transaction Risk Breakdown
                </p>
                <h3 className="mt-0.5 font-mono text-base font-semibold text-white">
                  {selected.transaction_id}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelected(null)}
                className="rounded-md p-1 text-slate-400 hover:bg-navy-800 hover:text-white"
                aria-label="Close transaction detail"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <span className="text-3xl font-semibold text-white tabular-nums">
                  {Number(selected.risk_score).toFixed(1)}
                </span>
                <div>
                  <p className="text-[11px] text-slate-400">/ 100 composite score</p>
                  <div className="mt-1 flex items-center gap-2">
                    <RiskBadge category={selected.risk_category} />
                    <span className="rounded bg-navy-800 px-2 py-0.5 text-[11px] text-slate-300">
                      {selected.detection_method}
                    </span>
                  </div>
                </div>
              </div>
              {selected.is_fraud_label !== null && selected.is_fraud_label !== undefined && (
                <span className="rounded-md border border-sky-500/30 bg-sky-500/10 px-2.5 py-1 text-[11px] text-sky-300">
                  Dataset label: {selected.is_fraud_label === 1 ? "Fraud (1)" : "Normal (0)"}
                </span>
              )}
            </div>

            <div className="mt-5 grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg border border-navy-800 bg-navy-950 p-3 text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Sender</span>
                  <Link
                    to={`/network?account=${encodeURIComponent(selected.sender_id)}`}
                    className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300"
                  >
                    {selected.sender_id} <GitFork className="h-3 w-3" />
                  </Link>
                </div>
                <div className="flex justify-between text-slate-300 tabular-nums">
                  <span className="text-slate-500">Balance (before → after)</span>
                  <span>
                    {Number(selected.old_balance_orig).toLocaleString()} →{" "}
                    {Number(selected.new_balance_orig).toLocaleString()}
                  </span>
                </div>
              </div>

              <div className="rounded-lg border border-navy-800 bg-navy-950 p-3 text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Receiver</span>
                  <Link
                    to={`/network?account=${encodeURIComponent(selected.receiver_id)}`}
                    className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300"
                  >
                    {selected.receiver_id} <GitFork className="h-3 w-3" />
                  </Link>
                </div>
                <div className="flex justify-between text-slate-300 tabular-nums">
                  <span className="text-slate-500">Balance (before → after)</span>
                  <span>
                    {Number(selected.old_balance_dest).toLocaleString()} →{" "}
                    {Number(selected.new_balance_dest).toLocaleString()}
                  </span>
                </div>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <ScoreBar label="ML (T)" value={selected.ml_score} />
              <ScoreBar label="GNN (G)" value={selected.gnn_score} />
              <ScoreBar label="Graph (N)" value={selected.graph_score} />
              <ScoreBar label="Rules (B)" value={selected.rule_score} />
            </div>

            <div className="mt-5">
              <p className="mb-2 text-xs font-semibold text-slate-200">Triggered Rules</p>
              {(selected.explanation_json?.triggered_rules || []).length === 0 ? (
                <p className="rounded-lg border border-navy-800 bg-navy-950 px-3 py-2.5 text-xs text-slate-500">
                  No rule heuristics triggered for this transaction.
                </p>
              ) : (
                <ul className="space-y-1.5">
                  {selected.explanation_json.triggered_rules.map((r) => (
                    <li
                      key={r.code}
                      className="rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-2 text-xs text-slate-300"
                    >
                      <span className="font-mono font-medium text-amber-400">{r.code}</span>
                      <span className="mx-1.5 text-slate-600">—</span>
                      {r.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <p className="mt-4 text-[11px] text-slate-500">
              Composite risk score is an analyst triage indicator, not a calibrated fraud probability.
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
