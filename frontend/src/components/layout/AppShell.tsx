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
  Compass,
  Cpu,
  Database,
  FileBarChart2,
  Flame,
  FlaskConical,
  FolderGit2,
  Gauge,
  LayoutDashboard,
  Library,
  LogIn,
  LogOut,
  MapPin,
  Moon,
  Network,
  SearchCheck,
  Settings,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  TrendingDown,
  X,
  Zap,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/primitives";

export const NAV_ITEMS = [
  { href: "/", label: "Executive Overview", icon: LayoutDashboard, section: "engineering" },
  { href: "/fleet", label: "Asset Fleet", icon: MapPin, section: "engineering" },
  { href: "/assets", label: "Asset Intelligence", icon: Cpu, section: "engineering" },
  { href: "/derating", label: "Derating Analysis", icon: TrendingDown, section: "engineering" },
  { href: "/thermal", label: "Thermal / IGBT Intelligence", icon: Flame, section: "engineering" },
  { href: "/efficiency", label: "Efficiency Analysis", icon: Gauge, section: "engineering" },
  { href: "/parameters", label: "Parameter Monitoring", icon: Activity, section: "engineering" },
  { href: "/transformers", label: "Transformer Intelligence", icon: Zap, section: "engineering" },
  { href: "/bess", label: "BESS Intelligence", icon: BatteryCharging, section: "engineering" },
  { href: "/performance", label: "Performance Analytics", icon: BarChart3, section: "analytics" },
  { href: "/behaviour", label: "Behaviour Discovery", icon: Compass, section: "analytics" },
  { href: "/investigations", label: "AI Investigation Centre", icon: Bot, section: "analytics" },
  { href: "/aegmo", label: "AEGMO Evidence Engine", icon: Network, section: "analytics" },
  { href: "/alerts", label: "Engineering Alerts", icon: AlertTriangle, section: "analytics" },
  { href: "/reliability", label: "Reliability & Lifetime", icon: ShieldCheck, section: "analytics" },
  { href: "/inspection", label: "Risk-Based Inspection", icon: SearchCheck, section: "analytics" },
  { href: "/engineering-library", label: "Engineering Model Library", icon: Library, section: "platform" },
  { href: "/model-lab", label: "ML & DL Laboratory", icon: FlaskConical, section: "platform" },
  { href: "/model-registry", label: "Model Registry", icon: FolderGit2, section: "platform" },
  { href: "/dataset-registry", label: "Dataset Registry", icon: Database, section: "platform" },
  { href: "/agents", label: "Agent Management", icon: SlidersHorizontal, section: "platform" },
  { href: "/reports", label: "Reports & Exports", icon: FileBarChart2, section: "platform" },
  { href: "/governance", label: "Governance & Audit", icon: ShieldCheck, section: "platform" },
  { href: "/settings", label: "System Settings", icon: Settings, section: "platform" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const {
    datasetId,
    setDatasetId,
    assetId,
    setAssetId,
    dateStart,
    setDateStart,
    dateEnd,
    setDateEnd,
    theme,
    toggleTheme,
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

  const dsQ = useQuery({
    queryKey: ["datasets"],
    queryFn: () => apiFetch<{ datasets: { id: string; name: string; source_type: string }[] }>("/api/v1/datasets"),
  });

  const assetsQ = useQuery({
    queryKey: ["assets", datasetId],
    queryFn: () => apiFetch<{ assets: { asset_id: string; asset_type: string }[] }>(`/api/v1/assets?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const overviewQ = useQuery({
    queryKey: ["overview-alerts", datasetId, assetId],
    queryFn: () =>
      apiFetch<{ kpis: { engineering_alerts: { total_active: number }; ai_investigation_status: { requiring_attention: number } } }>(
        `/api/v1/overview?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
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
      {/* Persistent Left Sidebar (21 Engineering & Governance Destinations) */}
      <aside className="sticky top-0 flex h-screen w-64 shrink-0 flex-col border-r border-[#6D8196]/35 bg-navy-900 text-slate-200">
        <div className="border-b border-[#6D8196]/35 px-4 py-3.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0047AB] font-display text-base font-bold text-[#82C8E5] ring-1 ring-[#82C8E5]/50">
              A
            </div>
            <div>
              <div className="font-display text-sm font-bold tracking-wide text-white">AEGIS ASSET</div>
              <div className="text-[10px] font-semibold tracking-wider text-[#82C8E5]">INTELLIGENCE v3.1</div>
            </div>
          </div>
          <p className="mt-1.5 text-[10px] leading-tight text-[#6D8196]">
            Agentic Engineering Intelligence &amp; Asset Reliability Platform
          </p>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
          {NAV_ITEMS.map((item, idx) => {
            const prevSec = idx > 0 ? NAV_ITEMS[idx - 1].section : null;
            const active = item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`);
            const Icon = item.icon;
            return (
              <React.Fragment key={item.href}>
                {item.section !== prevSec && (
                  <div className="px-2.5 pb-1 pt-2 text-[9px] font-bold uppercase tracking-wider text-[#6D8196]">
                    {item.section === "engineering"
                      ? "Inverter Engineering"
                      : item.section === "analytics"
                        ? "Diagnostics & Alerts"
                        : "Platform Administration"}
                  </div>
                )}
                <Link
                  href={item.href}
                  className={cn(
                    "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                    active
                      ? "bg-[#0047AB] text-white ring-1 ring-[#82C8E5]/50"
                      : "text-slate-300 hover:bg-[#6D8196]/20 hover:text-[#82C8E5]"
                  )}
                >
                  <Icon className={cn("h-3.5 w-3.5 shrink-0", active ? "text-[#82C8E5]" : "text-[#6D8196]")} />
                  <span className="truncate">{item.label}</span>
                </Link>
              </React.Fragment>
            );
          })}
        </nav>

        <div className="border-t border-[#6D8196]/35 px-3 py-2.5 text-[10px] text-[#6D8196]">
          <div>Decision-Support Only · No OT Actuation</div>
          <div className="mt-0.5 font-semibold text-[#82C8E5]">PV Inverter Derating &amp; Thermal Stack</div>
        </div>
      </aside>

      {/* Main Content Area + Top Control Bar */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-[#6D8196]/35 bg-navy-900/95 px-5 py-2.5 text-xs text-slate-200 backdrop-blur">
          <div className="flex flex-wrap items-center gap-2.5">
            <label className="flex items-center gap-1.5">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Dataset</span>
              <select
                value={datasetId}
                onChange={(e) => setDatasetId(e.target.value)}
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-xs text-slate-100 focus:border-[#82C8E5] focus:outline-none"
              >
                {(dsQ.data?.datasets || [
                  { id: "zenodo_17775544", name: "Zenodo 17775544", source_type: "MEASURED_PUBLIC" },
                  { id: "synthetic_pv_benchmark", name: "Synthetic Benchmark", source_type: "SYNTHETIC_PROXY" },
                ]).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.id} [{d.source_type}]
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1.5">
              <span className="text-[10px] font-bold uppercase text-[#6D8196]">Asset</span>
              <select
                value={assetId}
                onChange={(e) => setAssetId(e.target.value)}
                className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-xs text-slate-100 focus:border-[#82C8E5] focus:outline-none"
              >
                <option value="All Assets">All Assets</option>
                {(assetsQ.data?.assets || []).map((a) => (
                  <option key={a.asset_id} value={a.asset_id}>
                    {a.asset_id} ({a.asset_type})
                  </option>
                ))}
              </select>
            </label>

            <div className="flex items-center gap-1">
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

          <div className="flex items-center gap-2.5">
            <Link href="/alerts">
              <Badge tone={(overviewQ.data?.kpis?.engineering_alerts?.total_active ?? 0) > 0 ? "warn" : "ok"}>
                Active Alerts: {overviewQ.data?.kpis?.engineering_alerts?.total_active ?? 0} · Attention: {overviewQ.data?.kpis?.ai_investigation_status?.requiring_attention ?? 0}
              </Badge>
            </Link>

            <Badge tone={healthQ.data?.status === "ok" ? "ok" : "crit"}>
              API: {healthQ.data?.status === "ok" ? `Connected (${healthQ.data.models_registered} models)` : "Disconnected"}
            </Badge>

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

