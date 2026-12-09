"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";

export default function SystemSettingsPage() {
  const { user, loginWithCredentials, logout, theme, toggleTheme } = useAegisGlobal();
  const [maxSteps, setMaxSteps] = useState(12);
  const [cpduWindow, setCpduWindow] = useState(12);
  const [cpduZ, setCpduZ] = useState(2.5);
  const [cpduPmin, setCpduPmin] = useState(0.5);
  const [cpduQmin, setCpduQmin] = useState(0.7);
  const [username, setUsername] = useState("lead");
  const [password, setPassword] = useState("aegis-lead");
  const [authMsg, setAuthMsg] = useState("");
  const [suspectedPct, setSuspectedPct] = useState(8.0);
  const [confirmedPct, setConfirmedPct] = useState(15.0);
  const [severePct, setSeverePct] = useState(25.0);
  const [minExpKw, setMinExpKw] = useState(2.0);
  const [effWarnPct, setEffWarnPct] = useState(2.0);

  const q = useQuery({ queryKey: ["sys-settings"], queryFn: () => apiFetch("/api/v1/settings") });
  const tQ = useQuery({ queryKey: ["sys-thresholds"], queryFn: () => apiFetch("/api/v1/thresholds") });

  const threshMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/thresholds", {
        method: "PUT",
        body: JSON.stringify({
          min_expected_power_kw: minExpKw,
          derating_suspected_pct: suspectedPct,
          derating_confirmed_pct: confirmedPct,
          derating_severe_pct: severePct,
          min_consecutive_intervals: 3,
          efficiency_drop_warn_pct: effWarnPct,
          efficiency_drop_crit_pct: 4.0,
          cpdu_qmin: cpduQmin,
        }),
      }),
    onSuccess: () => tQ.refetch(),
  });

  const saveMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/settings", {
        method: "PUT",
        body: JSON.stringify({
          max_agent_steps: maxSteps,
          cpdu_window: cpduWindow,
          cpdu_z: cpduZ,
          cpdu_pmin: cpduPmin,
          cpdu_qmin: cpduQmin,
        }),
      }),
    onSuccess: () => q.refetch(),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const counts: Record<string, number> = q.data.database_tables || {};

  return (
    <div className="space-y-5">
      <SectionHeader title="System Settings, Authentication & OT Safety Boundaries" subtitle="FastAPI JWT RBAC session control, CPDU parameters & locked industrial safety guardrails" />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* RBAC Authentication Panel */}
        <div className="aegis-card space-y-3 p-4 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-display text-sm font-bold text-[#82C8E5]">Authenticated Operator Session (JWT)</span>
            <Badge tone={user.authenticated ? "ok" : "warn"}>{user.role}</Badge>
          </div>
          <p className="text-[#6D8196] dark:text-[#9EB0C2]">
            Active Identity: <strong className="text-slate-100">{user.display_name}</strong> ({user.username})
          </p>
          <div className="grid grid-cols-2 gap-2">
            <input value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Username (viewer / engineer / lead / admin)" className="rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5" />
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Password" className="rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5" />
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={async () => {
                setAuthMsg("");
                try {
                  await loginWithCredentials(username, password);
                  setAuthMsg("Authenticated cleanly via /api/v1/auth/login.");
                } catch (e: any) {
                  setAuthMsg(`Error: ${e.message}`);
                }
              }}
              className="rounded bg-[#0047AB] text-white px-3 py-1.5 font-bold "
            >
              Sign In / Switch Role
            </button>
            <button type="button" onClick={logout} className="rounded border border-slate-600 px-3 py-1.5">
              Sign Out to Viewer
            </button>
            <button type="button" onClick={toggleTheme} className="rounded border border-slate-600 px-3 py-1.5">
              Theme: {theme.toUpperCase()}
            </button>
          </div>
          {authMsg && <div className="text-[#82C8E5]">{authMsg}</div>}
        </div>

        {/* Locked Safety Boundaries & Runtime Defaults */}
        <div className="aegis-card space-y-3 p-4 text-xs">
          <div className="font-display text-sm font-bold text-[#82C8E5]">Locked Industrial Safety &amp; CPDU Defaults</div>
          <AlertBanner
            tone="ok"
            title="OT Safety Enforced in Backend"
            message="PLC / SCADA Write-Back = FALSE (Locked) · Autonomous Maintenance = FALSE (Locked) · Evidence Gate Bypass = IMPOSSIBLE."
          />
          <div className="grid grid-cols-3 gap-2">
            <label>Max Steps<input type="number" value={maxSteps} onChange={(e) => setMaxSteps(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
            <label>CPDU Window<input type="number" value={cpduWindow} onChange={(e) => setCpduWindow(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
            <label>Min Quality Q<input type="number" step="0.05" value={cpduQmin} onChange={(e) => setCpduQmin(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
          </div>
          <button type="button" onClick={() => saveMut.mutate()} className="rounded border border-[#0047AB] dark:border-[#82C8E5] px-3 py-1.5 font-semibold text-[#82C8E5]">
            Persist Runtime Defaults (Lead Reviewer+)
          </button>
          {saveMut.error && <ErrorPanel error={saveMut.error} />}
        </div>
      </div>

      <div className="aegis-card space-y-3 p-4 text-xs">
        <div className="flex items-center justify-between">
          <span className="font-display text-sm font-bold text-[#82C8E5]">Governed Engineering Threshold Policy (Zero-Hardcoding Registry)</span>
          <Badge tone="info">v{tQ.data?.policy_version || "1.0.0"}</Badge>
        </div>
        <p className="text-[#6D8196] dark:text-[#9EB0C2]">{tQ.data?.policy_source}</p>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <label>Min Expected kW<input type="number" step="0.5" value={minExpKw} onChange={(e) => setMinExpKw(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
          <label>Suspected Derate %<input type="number" step="1" value={suspectedPct} onChange={(e) => setSuspectedPct(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
          <label>Confirmed Derate %<input type="number" step="1" value={confirmedPct} onChange={(e) => setConfirmedPct(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
          <label>Severe Derate %<input type="number" step="1" value={severePct} onChange={(e) => setSeverePct(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
          <label>Eff Drop Warn %<input type="number" step="0.5" value={effWarnPct} onChange={(e) => setEffWarnPct(Number(e.target.value))} className="mt-1 w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1" /></label>
        </div>
        <button type="button" onClick={() => threshMut.mutate()} className="rounded border border-[#0047AB] dark:border-[#82C8E5] px-3 py-1.5 font-semibold text-[#82C8E5]">
          Update Governed Thresholds (Lead Reviewer+)
        </button>
        {threshMut.error && <ErrorPanel error={threshMut.error} />}
      </div>

      <SectionHeader title="Database Integrity Inventory (20 Relational Entities · SQLAlchemy ORM)" />
      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-5">
        {Object.entries(counts).map(([tbl, cnt]) => (
          <div key={tbl} className="aegis-card flex items-center justify-between px-3 py-2 text-xs">
            <span className="font-mono text-slate-300">{tbl}</span>
            <Badge tone="info">{cnt}</Badge>
          </div>
        ))}
      </div>
    </div>
  );
}

