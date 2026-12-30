export default function RiskBadge({ category }) {
  const styles = {
    "High Risk": "bg-rose-500/15 text-rose-300 border-rose-500/40",
    "Medium Risk": "bg-amber-500/15 text-amber-300 border-amber-500/40",
    "Low Risk": "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  };
  const cls = styles[category] || "bg-slate-700/40 text-slate-300 border-slate-600";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      {category || "Unknown"}
    </span>
  );
}
