const STATUS_STYLES = {
  OPEN: "bg-blue-500/10 text-blue-400 border-blue-500/30",
  IN_REVIEW: "bg-amber-500/10 text-amber-400 border-amber-500/30",
  ESCALATED: "bg-red-500/10 text-red-400 border-red-500/30",
  RESOLVED: "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
  FALSE_POSITIVE: "bg-slate-700/30 text-slate-300 border-slate-600/40",
};

export default function StatusBadge({ status }) {
  const key = (status || "").toUpperCase();
  const cls = STATUS_STYLES[key] || "bg-slate-700/30 text-slate-300 border-slate-600/40";
  const label = key ? key.replaceAll("_", " ") : "Unknown";
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] font-medium ${cls}`}
    >
      {label}
    </span>
  );
}
