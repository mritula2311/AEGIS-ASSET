"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { fmtNum, provenanceTone } from "@/lib/utils";

export default function EfficiencyAnalysisPage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();
  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["efficiency-ws", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/efficiency?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel label="Analyzing DC-to-AC conversion efficiency..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const eff = d.efficiency || {};
  const activeEff = eff.supported ? eff : eff.simulated_preview || {};
  const isSimulated = !eff.supported && Boolean(eff.simulated_preview);
  const ts: any[] = activeEff.timeseries || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));
  const provBadge = eff.supported ? eff.status : isSimulated ? activeEff.status : "NOT AVAILABLE — REQUIRED INPUT NOT PRESENT";

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Conversion Efficiency Analysis · ${d.selected_inverter}`}
        subtitle="Formula: Efficiency (%) = (AC Output Power / DC Input Power) × 100 · Requires valid DC and AC measurements"
        right={<Badge tone={provenanceTone(d.provenance)}>{d.provenance}</Badge>}
      />

      {!eff.supported ? (
        <AlertBanner
          tone="warn"
          title="SIMULATED FALLBACK ACTIVE — DC Input Telemetry Absent in Measured Dataset"
          message={`${eff.reason} The charts below display a transparent deterministic part-load simulation (${activeEff.formula}) for demonstration — NOT directly measured DC telemetry.`}
        />
      ) : (
        <AlertBanner
          tone={eff.deterioration_alert ? "warn" : "info"}
          title={eff.status}
          message={`${eff.reference_note} Boundary: ${eff.boundary_note}`}
        />
      )}

      {ts.length > 0 && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <KpiCard label={isSimulated ? "Simulated Efficiency" : "Current Efficiency"} value={`${fmtNum(activeEff.current_efficiency_pct, 2)}%`} foot={isSimulated ? "Simulated fallback" : "Latest valid interval"} tone={isSimulated ? "warn" : "ok"} />
            <KpiCard label="Average Efficiency" value={`${fmtNum(activeEff.average_efficiency_pct, 2)}%`} foot="Daytime P_dc > 1.0 kW" />
            <KpiCard label="Reference Baseline" value={`${fmtNum(activeEff.reference_efficiency_pct, 2)}%`} foot="Non-derated median" />
            <KpiCard label="Deviation vs Ref" value={`${activeEff.efficiency_deviation_pct >= 0 ? "+" : ""}${fmtNum(activeEff.efficiency_deviation_pct, 2)}%`} foot="Current minus reference" tone={activeEff.efficiency_deviation_pct <= -2 ? "warn" : "ok"} />
            <KpiCard label="Efficiency Trend" value={activeEff.trend_direction || "STABLE"} foot={provBadge} />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <EChart
              title="Instantaneous Efficiency vs Reference Baseline (%)"
              provenance={provBadge}
              height={300}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: timestamps },
                yAxis: { type: "value", name: "%", min: 82, max: 100 },
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "Efficiency (%)", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 2 }, data: ts.map((r) => r.efficiency_pct) },
                  { name: "Baseline (%)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", type: "dashed", width: 2 }, data: ts.map((r) => r.reference_efficiency_pct) },
                ],
              }}
            />

            <EChart
              title="Efficiency by AC Output Load Band"
              provenance={provBadge}
              height={300}
              option={{
                xAxis: { type: "category", data: (activeEff.vs_load || []).map((r: any) => r.bin), axisLabel: { rotate: 15, fontSize: 10 } },
                yAxis: { type: "value", name: "Eff (%)", min: 85, max: 100 },
                series: [
                  {
                    type: "bar",
                    data: (activeEff.vs_load || []).map((r: any, i: number) => ({
                      value: r.mean_eff_pct,
                      itemStyle: { color: AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length], borderRadius: [4, 4, 0, 0] },
                    })),
                  },
                ],
              }}
            />

            <EChart
              title="Efficiency vs Ambient Temperature (°C)"
              provenance={provBadge}
              height={285}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "Ambient (°C)" },
                yAxis: { type: "value", name: "Eff (%)", min: 85, max: 100 },
                series: [{ name: "Ambient vs Eff", type: "scatter", symbolSize: 5, itemStyle: { color: "#0047AB" }, data: (activeEff.vs_ambient || []).map((r: any) => [r.ambient_temp_c, r.efficiency_pct]) }],
              }}
            />

            <EChart
              title="Efficiency vs IGBT Junction Temperature (°C)"
              provenance={provBadge}
              height={285}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "IGBT Tj (°C)" },
                yAxis: { type: "value", name: "Eff (%)", min: 85, max: 100 },
                series: [{ name: "Tj vs Eff", type: "scatter", symbolSize: 5, itemStyle: { color: "#D97706" }, data: (activeEff.vs_tj || []).map((r: any) => [r.junction_temp_c, r.efficiency_pct]) }],
              }}
            />
          </div>

          <SectionHeader title="Efficiency Before, During & After Derating Events" />
          <DataTable
            data={activeEff.during_derating || []}
            pageSize={6}
            columns={[
              { accessorKey: "phase", header: "Operating Window" },
              { accessorKey: "intervals", header: "Intervals" },
              { accessorKey: "mean_efficiency_pct", header: "Mean Efficiency (%)" },
              { accessorKey: "mean_loss_kw", header: "Mean Total Losses (kW)" },
            ]}
          />
        </>
      )}

      {!eff.supported && (
        <>
          <SectionHeader title="Data Requirements for Measured Conversion Efficiency Validation" />
          <DataTable
            data={d.data_requirements || []}
            pageSize={8}
            columns={[
              { accessorKey: "item", header: "Required Signal / Parameter", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
              { accessorKey: "category", header: "Category" },
              { accessorKey: "why_required", header: "Engineering Purpose" },
              { accessorKey: "current_public_status", header: "Current Public Status" },
            ]}
          />
        </>
      )}
    </div>
  );
}
