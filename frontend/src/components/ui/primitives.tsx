"use client";

import React from "react";
import { cn } from "@/lib/utils";
import { normalizeProvenance, PROVENANCE_META } from "@/lib/provenance";
import { AlertCircle, AlertTriangle, CheckCircle2, HelpCircle, Info, ShieldAlert, Sliders } from "lucide-react";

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

export function ProvenanceBadge({ provenance, className }: { provenance?: string | null; className?: string }) {
  const p = normalizeProvenance(provenance);
  const meta = PROVENANCE_META[p];
  return (
    <span
      title={meta.shortDesc}
      className={cn(
        "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider",
        meta.badgeClass,
        className
      )}
    >
      {meta.label}
    </span>
  );
}

export interface KpiCardV4Data {
  key: string;
  label: string;
  available: boolean;
  display_value: string;
  unit?: string;
  provenance: string;
  timestamp?: string | null;
  source_id?: string;
  validation_status?: string;
  tooltip?: string;
  unavailable_reason?: string | null;
}

export function ProvenanceKpiCard({
  item,
  onInspectImpact,
}: {
  item: KpiCardV4Data;
  onInspectImpact?: (metricKey: string) => void;
}) {
  const p = normalizeProvenance(item.provenance);
  const meta = PROVENANCE_META[p];
  return (
    <div className={cn("aegis-card flex flex-col justify-between border-l-4 p-3.5 transition-all hover:border-[#82C8E5]/60", meta.borderAccent)}>
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#6D8196]">
            <span>{item.label}</span>
            {item.tooltip && (
              <span title={item.tooltip} className="cursor-help text-[#6D8196] hover:text-[#82C8E5]">
                <HelpCircle className="h-3.5 w-3.5" />
              </span>
            )}
          </div>
          <ProvenanceBadge provenance={p} />
        </div>

        <div
          className={cn(
            "mt-1.5 font-display text-xl font-bold tracking-tight",
            item.available ? "text-slate-900 dark:text-[#E8F1F8]" : "text-[#6D8196] dark:text-slate-400"
          )}
        >
          {item.display_value}
        </div>

        {!item.available && item.unavailable_reason && (
          <div className="mt-1 rounded bg-[#6D8196]/15 px-2 py-1 text-[10px] leading-snug text-slate-700 dark:text-slate-300">
            {item.unavailable_reason}
          </div>
        )}
      </div>

      <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-[#6D8196]/25 pt-1.5 text-[10px] text-[#6D8196] dark:text-[#9EB0C2]">
        <div className="truncate">
          <span className="font-mono">{item.source_id || "—"}</span>
          {item.timestamp && <span> · {String(item.timestamp).slice(0, 16)}</span>}
        </div>
        {onInspectImpact && (
          <button
            type="button"
            onClick={() => onInspectImpact(item.key)}
            className="inline-flex shrink-0 items-center gap-1 rounded border border-[#0047AB]/35 bg-[#0047AB]/10 px-1.5 py-0.5 font-semibold text-[#0047AB] hover:bg-[#0047AB]/20 dark:border-[#82C8E5]/35 dark:text-[#82C8E5]"
          >
            <Sliders className="h-2.5 w-2.5" />
            Impacts
          </button>
        )}
      </div>
    </div>
  );
}
