"use client";

import React, { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BatteryCharging,
  Bot,
  Building2,
  CheckCircle2,
  Compass,
  Cpu,
  Database,
  FileBarChart2,
  Flame,
  FlaskConical,
  FolderGit2,
  GitBranch,
  History,
  LayoutDashboard,
  Library,
  LogIn,
  LogOut,
  MapPin,
  Moon,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  SlidersHorizontal,
  Sparkles,
  Sun,
  TrendingDown,
  X,
  Zap,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/primitives";
import { ImpactingParametersDrawer } from "@/components/panels/ImpactingParametersDrawer";

export const NAV_ITEMS = [
  // 1. ASSET MANAGEMENT
  { href: "/", label: "Executive Overview", icon: LayoutDashboard, section: "Asset Management" },
  { href: "/fleet", label: "Asset Fleet", icon: MapPin, section: "Asset Management" },
  { href: "/assets", label: "Asset Intelligence", icon: Cpu, section: "Asset Management" },
  { href: "/site-overview", label: "Asset Comparison", icon: Building2, section: "Asset Management" },
  { href: "/transformers", label: "Transformer Intelligence", icon: Zap, section: "Asset Management" },
  { href: "/bess", label: "BESS Intelligence", icon: BatteryCharging, section: "Asset Management" },

  // 2. PERFORMANCE & ENGINEERING
  { href: "/derating", label: "Derating Analysis", icon: TrendingDown, section: "Performance & Engineering" },
  { href: "/thermal", label: "Thermal / IGBT Intelligence", icon: Flame, section: "Performance & Engineering" },
  { href: "/efficiency", label: "Efficiency Analysis", icon: Activity, section: "Performance & Engineering" },
  { href: "/performance", label: "Electrical Performance", icon: BarChart3, section: "Performance & Engineering" },
  { href: "/parameters", label: "Parameter Monitoring", icon: Sliders, section: "Performance & Engineering" },

  // 3. DIAGNOSTICS & RELIABILITY
  { href: "/fault-analysis", label: "Anomaly Detection", icon: Compass, section: "Diagnostics & Reliability" },
  { href: "/shap-explainability", label: "SHAP Explainability", icon: Sparkles, section: "Diagnostics & Reliability" },
  { href: "/investigations", label: "AI Investigation Centre", icon: Bot, section: "Diagnostics & Reliability" },
  { href: "/aegmo", label: "AEGMO Evidence Engine", icon: Network, section: "Diagnostics & Reliability" },
  { href: "/alerts", label: "Engineering Alerts", icon: AlertTriangle, section: "Diagnostics & Reliability" },
  { href: "/reliability", label: "Reliability & Lifetime", icon: ShieldCheck, section: "Diagnostics & Reliability" },
  { href: "/inspection", label: "Risk-Based Inspection", icon: ShieldAlert, section: "Diagnostics & Reliability" },
  { href: "/data-quality", label: "Data Quality", icon: BarChart3, section: "Diagnostics & Reliability" },
  { href: "/sensor-reliability", label: "Sensor Reliability", icon: Activity, section: "Diagnostics & Reliability" },

  // 4. MODEL & DATA MANAGEMENT
  { href: "/engineering-library", label: "Engineering Model Library", icon: Library, section: "Model & Data Management" },
  { href: "/model-lab", label: "ML & DL Laboratory", icon: FlaskConical, section: "Model & Data Management" },
  { href: "/model-applicability", label: "Model Applicability", icon: CheckCircle2, section: "Model & Data Management" },
  { href: "/engineering-parameters", label: "Engineering Parameters", icon: SlidersHorizontal, section: "Model & Data Management" },
  { href: "/model-registry", label: "Model Registry", icon: FolderGit2, section: "Model & Data Management" },
  { href: "/dataset-registry", label: "Dataset Registry", icon: Database, section: "Model & Data Management" },
  { href: "/agents", label: "Agent Management", icon: GitBranch, section: "Model & Data Management" },
  { href: "/investigation-history", label: "Investigation History", icon: History, section: "Model & Data Management" },

  // 5. GOVERNANCE
  { href: "/reports", label: "Reports & Exports", icon: FileBarChart2, section: "Governance" },
  { href: "/governance", label: "Governance & Audit", icon: ShieldCheck, section: "Governance" },
  { href: "/settings", label: "System Settings", icon: Settings, section: "Governance" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const {
    datasetId,
    setDatasetId,
    assetCategory,
    setAssetCategory,
    assetId,
    setAssetId,
    siteFilter,
    setSiteFilter,
    provenanceFilter,
    setProvenanceFilter,
    dateStart,
    setDateStart,
    dateEnd,
    setDateEnd,
    theme,
    toggleTheme,
    sidebarCollapsed,
    toggleSidebar,
    openImpactingDrawer,
    user,
    loginWithCredentials,
    logout,
  } = useAegisGlobal();

  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [username, setUsername] = useState("engineer");
  const [password, setPassword] = useState("aegis-engineer");
  const [authErr, setAuthErr] = useState("");

  const healthQ = useQuery({
    queryKey: ["health"],
    queryFn: () => apiFetch<{ status: string; version: string; models_registered: number }>("/api/v1/health"),
    refetchInterval: 25_000,
  });

  const ctxQ = useQuery({
    queryKey: ["v4-portfolio-ctx"],
    queryFn: () => apiFetch<{ datasets: any[]; asset_categories: string[]; assets: any[]; sites: any[]; provenance_taxonomy: string[] }>("/api/v1/v4/portfolio-context"),
  });

  const overviewQ = useQuery({
    queryKey: ["overview-alerts", datasetId, assetId],
    queryFn: () =>
      apiFetch<{ kpis: { engineering_alerts: { total_active: number }; ai_investigation_status: { requiring_attention: number } } }>(
        `/api/v1/overview?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
    enabled: datasetId !== "transformer_etth2" && datasetId !== "bess_nasa_22964185",
  });

  const allAssets: any[] = ctxQ.data?.assets || [];
  const filteredAssets = allAssets.filter((a) => {
    if (assetCategory !== "ALL" && a.asset_type !== assetCategory) return false;
    if (siteFilter !== "ALL" && a.site_name !== siteFilter) return false;
    return true;
  });

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthErr("");
    try {
      await loginWithCredentials(username, password);
      setAuthModalOpen(false);
    } catch (err: any) {
      setAuthErr(err.message || "Authentication failed");
    }
  };

  return (
    <div className="flex min-h-screen w-full">
      {/* Persistent Collapsible Sidebar (Section 2: Portfolio, Asset Intelligence, Diagnostics, AI Investigation, Engineering, Governance) */}
      <aside
        className={cn(
          "sticky top-0 flex h-screen shrink-0 flex-col border-r border-[#6D8196]/35 bg-navy-900 text-slate-200 transition-all duration-200",
          sidebarCollapsed ? "w-16" : "w-64"
        )}
      >
        <div className="flex items-center justify-between border-b border-[#6D8196]/35 px-3 py-3">
          {!sidebarCollapsed ? (
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#0047AB] font-display text-base font-bold text-[#82C8E5] ring-1 ring-[#82C8E5]/50">
                A
              </div>
              <div className="truncate">
                <div className="font-display text-sm font-bold tracking-wide text-white">AEGIS ASSET</div>
                <div className="text-[10px] font-semibold tracking-wider text-[#82C8E5]">INTELLIGENCE v4</div>
              </div>
            </div>
          ) : (
            <div className="mx-auto flex h-8 w-8 items-center justify-center rounded-lg bg-[#0047AB] font-display text-base font-bold text-[#82C8E5] ring-1 ring-[#82C8E5]/50">
              A
            </div>
          )}
          <button
            type="button"
            onClick={toggleSidebar}
            title={sidebarCollapsed ? "Expand Sidebar" : "Collapse Sidebar"}
            className="rounded p-1 text-[#6D8196] hover:bg-[#6D8196]/20 hover:text-[#82C8E5]"
          >
            {sidebarCollapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2 py-2.5">
          {NAV_ITEMS.map((item, idx) => {
            const prevSec = idx > 0 ? NAV_ITEMS[idx - 1].section : null;
            const active = item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`);
            const Icon = item.icon;
            return (
              <React.Fragment key={item.href}>
                {item.section !== prevSec && !sidebarCollapsed && (
                  <div className="px-2 pb-1 pt-2.5 text-[9px] font-bold uppercase tracking-wider text-[#6D8196]">
                    {item.section}
                  </div>
                )}
                <Link
                  href={item.href}
                  title={item.label}
                  className={cn(
                    "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                    sidebarCollapsed && "justify-center px-2",
                    active
                      ? "bg-[#0047AB] text-white ring-1 ring-[#82C8E5]/50"
                      : "text-slate-300 hover:bg-[#6D8196]/20 hover:text-[#82C8E5]"
                  )}
                >
                  <Icon className={cn("h-3.5 w-3.5 shrink-0", active ? "text-[#82C8E5]" : "text-[#6D8196]")} />
                  {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
                </Link>
              </React.Fragment>
            );
          })}
        </nav>

        {!sidebarCollapsed && (
          <div className="border-t border-[#6D8196]/35 px-3 py-2.5 text-[10px] text-[#6D8196]">
            <div>Decision-Support Only · No OT Actuation</div>
            <div className="mt-0.5 font-semibold text-[#82C8E5]">PV · Transformer · BESS Platform</div>
          </div>
        )}
      </aside>

      {/* Main Content + Section 5 Top Controls */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-2.5 border-b border-[#6D8196]/35 bg-navy-900/95 px-4 py-2 text-xs text-slate-200 backdrop-blur">
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Dataset</span>
              <select
                aria-label="Global Dataset Selector"
                value={datasetId}
                onChange={(e) => setDatasetId(e.target.value)}
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-xs text-slate-100 focus:border-[#82C8E5] focus:outline-none"
              >
                {(ctxQ.data?.datasets || [
                  { id: "zenodo_17775544", source_type: "MEASURED_PUBLIC" },
                  { id: "synthetic_pv_benchmark", source_type: "SYNTHETIC_PROXY" },
                ]).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.id} [{d.provenance_v4 || d.source_type}]
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Category</span>
              <select
                aria-label="Global Asset Category Selector"
                value={assetCategory}
                onChange={(e) => setAssetCategory(e.target.value)}
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-xs text-slate-100 focus:border-[#82C8E5] focus:outline-none"
              >
                <option value="ALL">All Categories</option>
                <option value="PV_INVERTER">PV Inverters</option>
                <option value="POWER_TRANSFORMER">Power Transformers</option>
                <option value="BESS">BESS</option>
              </select>
            </label>

            <label className="flex items-center gap-1">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Asset</span>
              <select
                aria-label="Global Asset Selector"
                value={assetId}
                onChange={(e) => setAssetId(e.target.value)}
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-xs text-slate-100 focus:border-[#82C8E5] focus:outline-none"
              >
                <option value="All Assets">All Assets</option>
                {filteredAssets.map((a) => (
                  <option key={a.asset_id} value={a.asset_id}>
                    {a.asset_id} ({a.asset_type})
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Site</span>
              <select
                aria-label="Global Site Selector"
                value={siteFilter}
                onChange={(e) => setSiteFilter(e.target.value)}
                className="max-w-[140px] rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-xs text-slate-100 focus:border-[#82C8E5] focus:outline-none"
              >
                <option value="ALL">All Sites</option>
                {(ctxQ.data?.sites || []).map((s) => (
                  <option key={s.site_name} value={s.site_name}>
                    {s.site_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Provenance</span>
              <select
                aria-label="Global Provenance Filter"
                value={provenanceFilter}
                onChange={(e) => setProvenanceFilter(e.target.value)}
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-xs text-slate-100 focus:border-[#82C8E5] focus:outline-none"
              >
                <option value="ALL">All Provenance</option>
                <option value="MEASURED">MEASURED</option>
                <option value="DERIVED">DERIVED</option>
                <option value="PREDICTED">PREDICTED</option>
                <option value="SIMULATED">SIMULATED</option>
                <option value="UNKNOWN">UNKNOWN</option>
              </select>
            </label>

            <div className="hidden items-center gap-1 2xl:flex">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Window</span>
              <input
                type="date"
                value={dateStart}
                onChange={(e) => setDateStart(e.target.value)}
                aria-label="Start date"
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-1.5 py-0.5 text-[11px] text-slate-200 focus:border-[#82C8E5] focus:outline-none"
              />
              <span className="text-[#6D8196]">–</span>
              <input
                type="date"
                value={dateEnd}
                onChange={(e) => setDateEnd(e.target.value)}
                aria-label="End date"
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-1.5 py-0.5 text-[11px] text-slate-200 focus:border-[#82C8E5] focus:outline-none"
              />
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => openImpactingDrawer("derating")}
              className="inline-flex items-center gap-1.5 rounded border border-[#82C8E5]/50 bg-[#0047AB]/35 px-2.5 py-1 text-xs font-semibold text-[#82C8E5] hover:bg-[#0047AB]/60"
            >
              <Sliders className="h-3.5 w-3.5" />
              Impacting Parameters
            </button>

            <Link href="/alerts">
              <Badge tone={(overviewQ.data?.kpis?.engineering_alerts?.total_active ?? 0) > 0 ? "warn" : "ok"}>
                Alerts: {overviewQ.data?.kpis?.engineering_alerts?.total_active ?? 0}
              </Badge>
            </Link>

            <Badge tone={healthQ.data?.status === "ok" ? "ok" : "crit"}>
              {healthQ.data?.status === "ok" ? "API OK" : "Offline"}
            </Badge>

            <Badge tone="info">Decision-Support Only</Badge>

            <button
              type="button"
              onClick={toggleTheme}
              title="Toggle Dark / Light Theme"
              className="rounded border border-[#6D8196]/50 p-1.5 hover:border-[#82C8E5] hover:text-[#82C8E5]"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>

            <div className="flex items-center gap-1.5 rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1">
              <span className="font-semibold text-[#82C8E5]">{user.display_name}</span>
              <span className="text-[10px] text-[#6D8196]">({user.role})</span>
              {user.authenticated ? (
                <button type="button" onClick={logout} title="Sign Out" className="ml-1 text-red-400 hover:text-red-300">
                  <LogOut className="h-3.5 w-3.5" />
                </button>
              ) : (
                <button type="button" onClick={() => setAuthModalOpen(true)} title="Sign In (JWT RBAC)" className="ml-1 text-[#82C8E5] hover:text-white">
                  <LogIn className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1620px] flex-1 p-5">{children}</main>
      </div>

      {/* Always-accessible Section 7 Impacting Parameters Drawer */}
      <ImpactingParametersDrawer />

      {/* Authentication Modal */}
      {authModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="aegis-card w-full max-w-md p-5 text-xs">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="font-display text-base font-bold text-[#0047AB] dark:text-[#82C8E5]">AEGIS Backend RBAC Sign-In</h3>
              <button type="button" onClick={() => setAuthModalOpen(false)}>
                <X className="h-4 w-4 text-[#6D8196]" />
              </button>
            </div>
            <p className="mb-3 text-[#6D8196] dark:text-slate-300">
              Mutating actions (investigations, uploads, approvals, lifecycle updates) enforce JWT roles on FastAPI.
              Demo accounts: <code className="text-[#82C8E5]">engineer/aegis-engineer</code>, <code className="text-[#82C8E5]">lead/aegis-lead</code>, <code className="text-[#82C8E5]">admin/aegis-admin</code>.
            </p>
            <form onSubmit={handleLogin} className="space-y-3">
              <div>
                <label className="mb-1 block font-semibold">Username</label>
                <input
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded border border-[#6D8196]/50 bg-navy-950 px-3 py-1.5 text-slate-100"
                />
              </div>
              <div>
                <label className="mb-1 block font-semibold">Password</label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded border border-[#6D8196]/50 bg-navy-950 px-3 py-1.5 text-slate-100"
                />
              </div>
              {authErr && <div className="text-red-400">{authErr}</div>}
              <button type="submit" className="w-full rounded bg-[#0047AB] py-2 font-bold text-white hover:bg-[#00398A]">
                Authenticate Session
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
