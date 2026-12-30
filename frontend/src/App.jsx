import { Navigate, Route, Routes } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import Layout from "./components/Layout";
import { useAuth } from "./context/AuthContext";
import AlertsPage from "./pages/AlertsPage";
import DashboardPage from "./pages/DashboardPage";
import InvestigationsPage from "./pages/InvestigationsPage";
import LoginPage from "./pages/LoginPage";
import ModelsPage from "./pages/ModelsPage";
import NetworkPage from "./pages/NetworkPage";
import SettingsPage from "./pages/SettingsPage";
import TransactionsPage from "./pages/TransactionsPage";

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-navy-950 text-slate-400">
        <div className="rounded-xl border border-navy-700 bg-navy-900 p-3 text-blue-400">
          <ShieldCheck className="h-6 w-6 animate-pulse" />
        </div>
        <p className="text-xs font-medium tracking-wide text-slate-400">Loading GraphGuard…</p>
      </div>
    );
  }
  return user ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage initialMode="login" />} />
      <Route path="/register" element={<LoginPage initialMode="register" />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <Layout />
          </ProtectedRoute>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="transactions" element={<TransactionsPage />} />
        <Route path="network" element={<NetworkPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="investigations" element={<InvestigationsPage />} />
        <Route path="models" element={<ModelsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
