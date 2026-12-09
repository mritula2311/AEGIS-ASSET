"use client";

import React, { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { fmtNum, provenanceTone } from "@/lib/utils";

export default function ParameterMonitoringPage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();
  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["params-ws", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/parameters?${qs.toString()}`),
  });
  const regQ = useQuery({
    queryKey: ["parameter-registry"],
    queryFn: () => apiFetch("/api/v1/multi-asset/parameter-registry"),
  });

  const [primarySig, setPrimarySig] = useState("ac_power_kw");
  const [secondarySig, setSecondarySig] = useState("irradiance_wm2");

  const avail: string[] = q.data?.available_signals || [];
  useEffect(() => {
    if (avail.length > 0 && !avail.includes(primarySig)) setPrimarySig(avail[0]);
    if (avail.length > 1 && !avail.includes(secondarySig)) setSecondarySig(avail[1]);
  }, [avail, primarySig, secondarySig]);

  if (q.isLoading) return <LoadingPanel label="Loading parameter registry and multi-axis monitoring series..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const s = d.parameter_summary || {};
  const ts: any[] = d.timeseries || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Parameter Monitoring & Signal Registry · ${d.selected_inverter}`}
        subtitle="Measured signals alongside clearly marked simulated fallback channels where OEM/DC/thermal sensors are absent"
        right={<Badge tone={provenanceTone(d.provenance)}>{d.provenance}</Badge>}
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <KpiCard label="Catalog Parameters" value={s.total_catalog_parameters ?? 16} foot="Canonical PV inverter matrix" />
        <KpiCard label="Monitored Signals" value={s.monitored_parameters ?? 0} foot="Present with valid values" tone="ok" />
        <KpiCard label="Simulated Fallback" value={s.unavailable_parameters ?? 0} foot="Absent inputs simulated for demo" tone="warn" />
        <KpiCard label="Out-of-Range" value={s.outside_operating_range ?? 0} foot="Latest reading vs bounds" tone={(s.outside_operating_range ?? 0) > 0 ? "crit" : "ok"} />
        <KpiCard label="Abnormal Trends" value={s.abnormal_trend_parameters ?? 0} foot="24-step slope > 1.8σ" tone={(s.abnormal_trend_parameters ?? 0) > 0 ? "warn" : "ok"} />
      </div>

      {/* Multi-Parameter Dual-Axis Interactive Comparison Chart with Distinct Left/Right Axis Colors */}
      <div className="aegis-card space-y-3 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">Selectable Multi-Parameter Time-Series Comparison</div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1.5">
              <span className="font-semibold text-[#0047AB] dark:text-[#82C8E5]">Left Axis:</span>
              <select value={primarySig} onChange={(e) => setPrimarySig(e.target.value)} className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-slate-100">
                {avail.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
            <label className="flex items-center gap-1.5">
              <span className="font-semibold text-amber-500">Right Axis:</span>
              <select value={secondarySig} onChange={(e) => setSecondarySig(e.target.value)} className="rounded border border-[#6D8196]/50 bg-navy-950 px-2 py-1 text-slate-100">
                {avail.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
          </div>
        </div>
        <EChart
          title={`${primarySig} vs ${secondarySig}`}
          provenance={primarySig.includes("(SIM)") || secondarySig.includes("(SIM)") ? "MIXED + SIMULATED FALLBACK" : d.provenance}
          height={335}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: timestamps },
            yAxis: [{ type: "value", name: primarySig }, { type: "value", name: secondarySig }],
            dataZoom: [{ type: "inside" }, { type: "slider", height: 16 }],
            series: [
              { name: primarySig, type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: ts.map((r) => r[primarySig]) },
              { name: secondarySig, type: "line", yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", width: 2 }, data: ts.map((r) => r[secondarySig]) },
            ],
          }}
        />
      </div>

      <SectionHeader title="Inverter Operating Parameters Matrix (Measured / Simulated Fallback / Model Estimate)" />
      <DataTable
        data={d.parameter_table || []}
        pageSize={20}
        exportName={`aegis_parameter_health_${datasetId}`}
        columns={[
          { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold text-slate-800 dark:text-slate-100">{String(c.getValue())}</span> },
          {
            accessorKey: "latest_value",
            header: "Measured / Sim Value",
            cell: (c) => {
              const v = c.getValue() as number | null;
              const simV = (c.row.original as any).simulated_value as number | undefined;
              if (v != null) return fmtNum(v, 3);
              if (simV != null) return <span className="text-amber-500">~{fmtNum(simV, 3)} (SIM)</span>;
              return "—";
            },
          },
          { accessorKey: "unit", header: "Unit" },
          {
            accessorKey: "measurement_classification",
            header: "Classification",
            cell: (c) => {
              const v = String(c.getValue());
              const hasSim = (c.row.original as any).simulated_value != null;
              const label = v.includes("NOT AVAILABLE") && hasSim ? "SIMULATED FALLBACK (INPUT ABSENT)" : v;
              const tone = label.includes("NOT AVAILABLE") ? "crit" : label.includes("SIMULATED") || label.includes("SYNTHETIC") ? "warn" : "ok";
              return <Badge tone={tone}>{label}</Badge>;
            },
          },
          { accessorKey: "operating_range", header: "Operating Range" },
          { accessorKey: "trend", header: "Trend" },
          { accessorKey: "alert_status", header: "Status" },
          { accessorKey: "model_dependencies", header: "Model Dependencies" },
        ]}
      />

      <SectionHeader
        title={`Versioned Multi-Asset Engineering Parameter Registry (v${regQ.data?.version || "2.0.0"})`}
        subtitle="Published, derived, user-supplied, and blocked parameters with literature page citations (never silently substituted)"
      />
      <DataTable
        data={regQ.data?.parameters || []}
        pageSize={12}
        exportName="aegis_versioned_parameter_registry"
        columns={[
          { accessorKey: "parameter_id", header: "Param ID", cell: (c) => <span className="font-mono text-xs text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "name", header: "Parameter Name" },
          { accessorKey: "asset_scope", header: "Asset Scope" },
          { accessorKey: "component_scope", header: "Component" },
          {
            accessorKey: "numerical_value",
            header: "Value",
            cell: (c) => (c.getValue() != null ? fmtNum(Number(c.getValue()), 4) : <span className="text-red-500 font-semibold">UNKNOWN / BLOCKED</span>),
          },
          { accessorKey: "unit", header: "Unit" },
          { accessorKey: "provenance", header: "Provenance", cell: (c) => <Badge tone={provenanceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "source", header: "Source & Citation" },
          { accessorKey: "source_page", header: "Page" },
          { accessorKey: "approval_status", header: "Approval Status" },
        ]}
      />
    </div>
  );
}
