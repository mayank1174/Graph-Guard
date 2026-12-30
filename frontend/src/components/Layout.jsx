import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Briefcase,
  GitFork,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  Table2,
  X,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

const navItems = [
  { to: "/", label: "Overview", icon: Activity, section: "Monitor" },
  { to: "/transactions", label: "Transactions", icon: Table2, section: "Monitor" },
  { to: "/network", label: "Network Analysis", icon: GitFork, section: "Investigate" },
  { to: "/alerts", label: "Fraud Alerts", icon: AlertTriangle, section: "Investigate" },
  { to: "/investigations", label: "Investigations", icon: Briefcase, section: "Investigate" },
  { to: "/models", label: "Model Analytics", icon: BarChart3, section: "Intelligence" },
  { to: "/settings", label: "Settings", icon: Settings, section: "System" },
];

const PAGE_TITLES = {
  "/": "Overview",
  "/transactions": "Transactions",
  "/network": "Network Analysis",
  "/alerts": "Fraud Alerts",
  "/investigations": "Investigations",
  "/models": "Model Analytics",
  "/settings": "Settings",
};

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const currentTitle = PAGE_TITLES[location.pathname] || "GraphGuard";

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-navy-800 px-4 py-4">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg border border-blue-500/30 bg-blue-500/10 p-1.5 text-blue-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-white">GraphGuard</h1>
            <p className="text-[11px] text-slate-500">Fraud Intelligence</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded-md p-1 text-slate-400 hover:bg-navy-800 hover:text-white lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={() => setMobileOpen(false)}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-lg border px-3 py-2 text-[13px] font-medium transition ${
                isActive
                  ? "border-blue-500/30 bg-blue-500/10 text-blue-300"
                  : "border-transparent text-slate-400 hover:bg-navy-800/70 hover:text-slate-100"
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="mx-3 mb-3 rounded-lg border border-amber-500/20 bg-amber-500/5 px-3 py-2.5 text-[11px] leading-relaxed text-amber-200/75">
        Synthetic PaySim mobile-money schema. Not real banking or UPI data.
      </div>

      <div className="border-t border-navy-800 px-3 py-3">
        <div className="flex items-center justify-between gap-2 rounded-lg px-2 py-1.5">
          <div className="min-w-0">
            <p className="truncate text-xs font-medium text-slate-200">{user?.full_name || "Analyst"}</p>
            <p className="truncate text-[11px] text-slate-500">{user?.email}</p>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            title="Sign out"
            aria-label="Sign out"
            className="rounded-md p-1.5 text-slate-400 hover:bg-navy-800 hover:text-red-400 transition"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-navy-950 text-slate-100">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 border-r border-navy-800 bg-navy-900 lg:block">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-50 w-60 max-w-[80vw] border-r border-navy-800 bg-navy-900 shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-navy-800 bg-navy-950/90 px-4 backdrop-blur sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-md border border-navy-700 bg-navy-900 p-1.5 text-slate-300 hover:bg-navy-800 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 text-xs">
              <span className="hidden text-slate-500 sm:inline">GraphGuard</span>
              <span className="hidden text-slate-700 sm:inline">/</span>
              <span className="font-medium text-slate-200">{currentTitle}</span>
            </div>
          </div>
          <div className="flex items-center gap-2 text-[11px] text-slate-400">
            <span className="hidden rounded-md border border-navy-700 bg-navy-900 px-2 py-1 capitalize sm:inline-flex">
              {user?.role || "analyst"}
            </span>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
