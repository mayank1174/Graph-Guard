import { useCallback, useEffect, useState } from "react";
import { AlertCircle, RotateCcw, Save } from "lucide-react";
import api from "../api/client";
import ConfirmDialog from "../components/ConfirmDialog";
import { useToast } from "../context/ToastContext";

const DEFAULTS = {
  weight_ml: 0.35,
  weight_gnn: 0.3,
  weight_graph: 0.15,
  weight_rule: 0.2,
  threshold_medium: 40,
  threshold_high: 70,
};

export default function SettingsPage() {
  const toast = useToast();
  const [form, setForm] = useState(DEFAULTS);
  const [saved, setSaved] = useState(DEFAULTS);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [confirmSave, setConfirmSave] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.get("/api/fraud/config");
      const cfg = {
        weight_ml: Number(res.data.weight_ml ?? DEFAULTS.weight_ml),
        weight_gnn: Number(res.data.weight_gnn ?? DEFAULTS.weight_gnn),
        weight_graph: Number(res.data.weight_graph ?? DEFAULTS.weight_graph),
        weight_rule: Number(res.data.weight_rule ?? DEFAULTS.weight_rule),
        threshold_medium: Number(res.data.threshold_medium ?? DEFAULTS.threshold_medium),
        threshold_high: Number(res.data.threshold_high ?? DEFAULTS.threshold_high),
      };
      setForm(cfg);
      setSaved(cfg);
    } catch (err) {
      setError(err.response?.data?.detail || "Failed to load fraud engine configuration.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const weightSum =
    Number(form.weight_ml) +
    Number(form.weight_gnn) +
    Number(form.weight_graph) +
    Number(form.weight_rule);

  const validationError = (() => {
    const weights = [form.weight_ml, form.weight_gnn, form.weight_graph, form.weight_rule];
    if (weights.some((w) => Number.isNaN(w) || w < 0 || w > 1)) {
      return "Each component weight must be between 0.0 and 1.0.";
    }
    if (weightSum <= 0) {
      return "At least one component weight must be greater than 0.";
    }
    if (form.threshold_medium < 0 || form.threshold_high > 100) {
      return "Risk thresholds must be between 0 and 100.";
    }
    if (form.threshold_medium >= form.threshold_high) {
      return "Medium risk threshold must be strictly less than High risk threshold.";
    }
    return "";
  })();

  const isDirty = JSON.stringify(form) !== JSON.stringify(saved);

  const updateField = (key, raw) => {
    const val = Number(raw);
    setForm((prev) => ({ ...prev, [key]: Number.isNaN(val) ? 0 : val }));
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (validationError) {
      toast.error(validationError);
      return;
    }
    setConfirmSave(true);
  };

  const persistConfig = async () => {
    setSaving(true);
    setError("");
    try {
      const res = await api.put("/api/fraud/config", form);
      setForm(res.data);
      setSaved(res.data);
      setConfirmSave(false);
      toast.success("Hybrid fraud engine configuration saved.");
    } catch (err) {
      const msg = err.response?.data?.detail || "Failed to save configuration.";
      setError(msg);
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-white">Settings</h2>
        <p className="mt-0.5 text-xs text-slate-400">
          Configure the hybrid risk scoring weights and alert tier thresholds persisted in the backend (<span className="font-mono">/api/fraud/config</span>).
        </p>
      </div>

      {error && (
        <div className="flex items-center gap-2.5 rounded-lg border border-red-500/35 bg-red-500/10 px-4 py-3 text-xs text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="h-64 animate-pulse rounded-xl border border-navy-800 bg-navy-900" />
      ) : (
        <form onSubmit={handleSubmit} className="space-y-5">
          <div className="rounded-xl border border-navy-800 bg-navy-900 p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">Hybrid Component Weights</h3>
              <span
                className={`text-xs font-mono tabular-nums ${
                  Math.abs(weightSum - 1) < 0.001 ? "text-emerald-400" : "text-amber-400"
                }`}
              >
                Sum: {weightSum.toFixed(2)}
              </span>
            </div>
            <p className="mb-4 text-xs text-slate-500">
              Weights are automatically normalized during scoring if a component (such as GNN) is unavailable.
            </p>

            <div className="grid gap-4 sm:grid-cols-2">
              {[
                { key: "weight_ml", label: "Traditional ML (T)", desc: "Tabular classifiers & anomaly score" },
                { key: "weight_gnn", label: "Graph Neural Network (G)", desc: "GraphSAGE edge risk signal" },
                { key: "weight_graph", label: "Graph Analytics (N)", desc: "Cycles, betweenness & degree risk" },
                { key: "weight_rule", label: "Rule Heuristics (B)", desc: "Deterministic balance & velocity rules" },
              ].map(({ key, label, desc }) => (
                <div key={key} className="rounded-lg border border-navy-800 bg-navy-950 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <label htmlFor={key} className="text-xs font-medium text-slate-200">
                      {label}
                    </label>
                    <input
                      id={key}
                      type="number"
                      step="0.05"
                      min="0"
                      max="1"
                      value={form[key]}
                      onChange={(e) => updateField(key, e.target.value)}
                      className="w-20 rounded-md border border-navy-700 bg-navy-900 px-2 py-1 text-right font-mono text-xs text-white focus:border-blue-500 focus:outline-none"
                    />
                  </div>
                  <p className="mt-1 text-[11px] text-slate-500">{desc}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-navy-800 bg-navy-900 p-5">
            <h3 className="text-sm font-semibold text-white">Risk Tier Thresholds (0–100)</h3>
            <p className="mt-1 mb-4 text-xs text-slate-500">
              Determines when scored transactions are classified as Medium Risk or High Risk alerts.
            </p>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-lg border border-navy-800 bg-navy-950 p-3.5">
                <label htmlFor="threshold_medium" className="block text-xs font-medium text-amber-400">
                  Medium Risk Threshold
                </label>
                <input
                  id="threshold_medium"
                  type="number"
                  step="1"
                  min="0"
                  max="99"
                  value={form.threshold_medium}
                  onChange={(e) => updateField("threshold_medium", e.target.value)}
                  className="mt-2 w-full rounded-md border border-navy-700 bg-navy-900 px-3 py-1.5 font-mono text-xs text-white focus:border-blue-500 focus:outline-none"
                />
              </div>

              <div className="rounded-lg border border-navy-800 bg-navy-950 p-3.5">
                <label htmlFor="threshold_high" className="block text-xs font-medium text-red-400">
                  High Risk Threshold
                </label>
                <input
                  id="threshold_high"
                  type="number"
                  step="1"
                  min="1"
                  max="100"
                  value={form.threshold_high}
                  onChange={(e) => updateField("threshold_high", e.target.value)}
                  className="mt-2 w-full rounded-md border border-navy-700 bg-navy-900 px-3 py-1.5 font-mono text-xs text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>

            {validationError && (
              <p className="mt-3 text-xs text-red-400">{validationError}</p>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-end gap-2.5">
            <button
              type="button"
              onClick={() => setForm(DEFAULTS)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-900 px-3.5 py-2 text-xs font-medium text-slate-300 hover:bg-navy-800 transition"
            >
              <RotateCcw className="h-3.5 w-3.5" /> Load Defaults
            </button>
            <button
              type="submit"
              disabled={saving || Boolean(validationError) || !isDirty}
              className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50 transition"
            >
              <Save className="h-3.5 w-3.5" /> Save Changes
            </button>
          </div>
        </form>
      )}

      <ConfirmDialog
        open={confirmSave}
        title="Save Fraud Engine Configuration"
        message="Apply these updated scoring weights and risk tier thresholds? Future transaction scoring and CSV uploads will use the new configuration (recorded in the audit log)."
        confirmLabel="Save Configuration"
        busy={saving}
        onConfirm={persistConfig}
        onCancel={() => !saving && setConfirmSave(false)}
      />
    </div>
  );
}
