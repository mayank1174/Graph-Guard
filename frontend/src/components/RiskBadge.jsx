export default function RiskBadge({ category }) {
  const styles = {
    "High Risk": "bg-red-500/10 text-red-400 border-red-500/30",
    "Medium Risk": "bg-amber-500/10 text-amber-400 border-amber-500/30",
    "Low Risk": "bg-emerald-500/10 text-emerald-400 border-emerald-500/30",
  };
  const dotStyles = {
    "High Risk": "bg-red-400",
    "Medium Risk": "bg-amber-400",
    "Low Risk": "bg-emerald-400",
  };
  const cls = styles[category] || "bg-slate-700/30 text-slate-300 border-slate-600/50";
  const dotCls = dotStyles[category] || "bg-slate-400";

  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] font-medium ${cls}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${dotCls}`} />
      {category || "Unknown"}
    </span>
  );
}
