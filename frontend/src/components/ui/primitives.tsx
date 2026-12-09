"use client";

import React from "react";
import { cn } from "@/lib/utils";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, ShieldAlert } from "lucide-react";

export function Badge({
  children,
  tone = "neutral",
  className,
}: {
  children: React.ReactNode;
  tone?: "ok" | "warn" | "crit" | "info" | "neutral";
  className?: string;
}) {
  const palette: Record<string, string> = {
    ok: "bg-[#82C8E5]/15 text-[#0047AB] dark:text-[#82C8E5] border-[#0047AB]/40 dark:border-[#82C8E5]/45",
    warn: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40",
    crit: "bg-red-500/15 text-red-700 dark:text-red-300 border-red-500/40",
    info: "bg-[#0047AB]/15 text-[#0047AB] dark:text-[#82C8E5] border-[#0047AB]/40 dark:border-[#82C8E5]/40",
    neutral: "bg-[#6D8196]/20 text-slate-700 dark:text-slate-200 border-[#6D8196]/45",
  };
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold tracking-wide", palette[tone], className)}>
      {children}
    </span>
  );
}

export function KpiCard({
  label,
  value,
  foot,
  tone = "info",
}: {
  label: string;
  value: string | number;
  foot?: string;
  tone?: "ok" | "warn" | "crit" | "info";
}) {
  const accent: Record<string, string> = {
    ok: "border-l-[#0047AB] dark:border-l-[#82C8E5]",
    warn: "border-l-amber-600 dark:border-l-amber-400",
    crit: "border-l-red-600 dark:border-l-red-400",
    info: "border-l-[#6D8196] dark:border-l-[#0047AB]",
  };
  return (
    <div className={cn("aegis-card border-l-4 p-4 transition-all hover:border-[#82C8E5]/60", accent[tone])}>
      <div className="text-[11px] font-bold uppercase tracking-wider text-[#6D8196]">{label}</div>
      <div className="mt-1.5 font-display text-2xl font-bold tracking-tight text-slate-900 dark:text-[#E8F1F8]">{value}</div>
      {foot && <div className="mt-1 truncate text-xs text-[#6D8196] dark:text-[#9EB0C2]">{foot}</div>}
    </div>
  );
}

export function SectionHeader({ title, subtitle, right }: { title: string; subtitle?: string; right?: React.ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-end justify-between gap-2 border-b border-[#6D8196]/35 pb-2">
      <div>
        <h2 className="font-display text-lg font-bold tracking-tight text-[#0047AB] dark:text-[#82C8E5]">{title}</h2>
        {subtitle && <p className="text-xs text-[#6D8196] dark:text-[#9EB0C2]">{subtitle}</p>}
      </div>
      {right}
    </div>
  );
}

export function AlertBanner({
  tone = "info",
  title,
  message,
}: {
  tone?: "ok" | "warn" | "crit" | "info";
  title: string;
  message: string;
}) {
  const styles: Record<string, string> = {
    ok: "border-[#0047AB]/45 bg-[#0047AB]/10 text-[#0047AB] dark:border-[#82C8E5]/45 dark:bg-[#0047AB]/20 dark:text-[#E8F1F8]",
    warn: "border-amber-600/45 bg-amber-500/10 text-amber-900 dark:text-amber-100",
    crit: "border-red-600/45 bg-red-500/10 text-red-900 dark:text-red-100",
    info: "border-[#6D8196]/50 bg-[#82C8E5]/10 text-slate-800 dark:bg-[#0047AB]/15 dark:text-[#E8F1F8]",
  };
  const Icon = tone === "ok" ? CheckCircle2 : tone === "warn" ? AlertTriangle : tone === "crit" ? ShieldAlert : Info;
  return (
    <div className={cn("flex items-start gap-3 rounded-lg border px-4 py-3 text-xs", styles[tone])}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0 text-[#0047AB] dark:text-[#82C8E5]" />
      <div>
        <div className="font-semibold">{title}</div>
        <div className="mt-0.5 opacity-90">{message}</div>
      </div>
    </div>
  );
}

export function LoadingPanel({ label = "Loading engineering data from FastAPI backend..." }: { label?: string }) {
  return (
    <div className="aegis-card flex h-44 items-center justify-center text-sm text-[#6D8196]">
      <div className="flex items-center gap-2">
        <span className="h-3 w-3 animate-pulse rounded-full bg-[#0047AB] dark:bg-[#82C8E5]" />
        <span>{label}</span>
      </div>
    </div>
  );
}

export function ErrorPanel({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="flex items-center gap-3 rounded-lg border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-700 dark:text-red-300">
      <AlertCircle className="h-5 w-5 shrink-0" />
      <span>Backend error: {msg}</span>
    </div>
  );
}
