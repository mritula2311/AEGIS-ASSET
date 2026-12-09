"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone, fmtNum, provenanceTone } from "@/lib/utils";

export default function ThermalIntelligencePage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();
  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["thermal", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/thermal?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel label="Loading IGBT thermal intelligence & model applicability..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const imp = d.thermal_impact || {};
  const sim = imp.simulated_preview;
  const isSimulated = !d.junction_temp_supported && Boolean(sim);

  const ts: any[] = d.junction_temp_supported ? d.timeseries || [] : sim?.series || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));
  const ser: any[] = d.junction_temp_supported ? imp.series || [] : sim?.series || [];
  const sTimestamps = ser.map((r) => String(r.timestamp || "").slice(0, 16));
  const tjLimit = d.junction_temp_supported ? imp.tj_limit_c : sim?.tj_limit_c;
  const rainCycles: any[] = d.junction_temp_supported ? d.rainflow?.cycles || [] : sim?.rainflow_cycles || [];
  const prov = d.provenance || "UNKNOWN";
  const chartProv = d.junction_temp_supported ? "SYNTHETIC PROXY — DEMONSTRATION ONLY" : "SIMULATED FALLBACK — INPUTS ABSENT";

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Thermal / IGBT Intelligence · ${d.selected_inverter || assetId}`}
        subtitle="IGBT junction temperature, semiconductor losses, thermal RC models, Rainflow cycles & thermal impact on derating/efficiency"
        right={<Badge tone={provenanceTone(prov)}>{prov}</Badge>}
      />

      {!d.junction_temp_supported ? (
        <AlertBanner
          tone="warn"
          title="SIMULATED RC FALLBACK ACTIVE — Measured IGBT & Heatsink Telemetry Absent"
          message={`Zenodo 17775544 measures ambient temperature only. The interactive charts below display a transparent deterministic thermal RC simulation (${sim?.formula || "RC estimate"}) for demonstration — NOT real IGBT measurements. Switch Dataset to synthetic_pv_benchmark to inspect Track B synthetic proxy models.`}
        />
      ) : (
        <AlertBanner
          tone="warn"
          title="SYNTHETIC PROXY — DEMONSTRATION ONLY"
          message="Thermal channels in this benchmark are synthetic engineering proxies (`junction_temp_c`). They validate the thermal modelling workflow and MUST NOT be reported as field-measured IGBT junction-temperature accuracy."
        />
      )}

      {/* A. Thermal Parameter Monitoring Table */}
      <SectionHeader title="A. Thermal Parameter Monitoring & Provenance" />
      <DataTable
        data={(imp.thermal_parameters || []).map((row: any) => ({
          ...row,
          display_val:
            row.latest_value != null
              ? fmtNum(row.latest_value, 3)
              : row.parameter === "junction_temp_c" && sim?.latest_tj_c != null
                ? `~${fmtNum(sim.latest_tj_c, 2)} (SIM)`
                : row.parameter === "heatsink_temp_c" && sim?.latest_heatsink_c != null
                  ? `~${fmtNum(sim.latest_heatsink_c, 2)} (SIM)`
                  : "—",
        }))}
        pageSize={10}
        columns={[
          { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold text-slate-800 dark:text-slate-100">{String(c.getValue())}</span> },
          { accessorKey: "display_val", header: "Latest / Sim Value" },
          { accessorKey: "unit", header: "Unit" },
          {
            accessorKey: "status",
            header: "Classification",
            cell: (c) => {
              const s = String(c.getValue());
              return <Badge tone={s.includes("NOT AVAILABLE") ? "warn" : s.includes("SYNTHETIC") ? "warn" : "ok"}>{s}</Badge>;
            },
          },
          { accessorKey: "provenance", header: "Provenance Source" },
        ]}
      />

      {/* C. 10 IGBT-Related Graphs with Distinct Multi-Color Palette */}
      {(d.junction_temp_supported || isSimulated) && (
        <>
          <SectionHeader
            title="B. IGBT Thermal Trajectory, Relationships & Headroom Analysis"
            subtitle={`Reference Limit: ${tjLimit ?? "Unconfigured"} °C (${d.junction_temp_supported ? imp.tj_limit_source : "Simulated Demo Limit 115 °C"})`}
          />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* 1. Tj vs time */}
            <EChart
              title="1. IGBT Junction, Heatsink & Ambient Temperature vs Time (°C)"
              provenance={chartProv}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: timestamps },
                yAxis: { type: "value", name: "°C" },
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "IGBT Tj (°C)", type: "line" as const, showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C", width: 2 }, data: ts.map((r) => r.junction_temp_c) },
                  { name: "Heatsink (°C)", type: "line" as const, showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", width: 1.8 }, data: ts.map((r) => r.heatsink_temp_c) },
                  { name: "Ambient (°C)", type: "line" as const, showSymbol: false, itemStyle: { color: "#82C8E5" }, lineStyle: { color: "#82C8E5", width: 1.5 }, data: ts.map((r) => r.ambient_temp_c) },
                  ...(tjLimit != null ? [{ name: `Ref Limit (${tjLimit} °C)`, type: "line" as const, showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { type: "dotted" as const, color: "#0047AB", width: 2 }, data: timestamps.map(() => tjLimit) }] : []),
                ],
              }}
            />

            {/* 2. Thermal Headroom vs Time (or Predicted vs Observed when Track B models ran) */}
            {d.junction_temp_supported && ts.some((r) => r.pred_tj_hybrid != null) ? (
              <EChart
                title="2. Temperature Prediction (Hybrid & RC) vs Observed Tj (°C)"
                provenance="MODEL ESTIMATE vs SYNTHETIC PROXY"
                option={{
                  legend: { top: 4 },
                  xAxis: { type: "category", data: timestamps },
                  yAxis: { type: "value", name: "°C" },
                  series: [
                    { name: "Observed Tj", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: ts.map((r) => r.junction_temp_c) },
                    { name: "Hybrid ML Tj", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: ts.map((r) => r.pred_tj_hybrid) },
                    { name: "RC Baseline", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E" }, data: ts.map((r) => r.tj_physics_c) },
                  ],
                }}
              />
            ) : (
              <EChart
                title="2. Thermal Headroom Over Time (°C below Reference Limit)"
                provenance={chartProv}
                option={{
                  xAxis: { type: "category", data: sTimestamps },
                  yAxis: { type: "value", name: "Headroom (°C)" },
                  series: [{ name: "Headroom (°C)", type: "line", areaStyle: { color: "rgba(15, 118, 110, 0.22)" }, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 2 }, showSymbol: false, data: ser.map((r) => r.thermal_headroom_c) }],
                }}
              />
            )}

            {/* 3. Tj vs AC Power */}
            <EChart
              title="3. IGBT Junction Temp (°C) vs AC Output Power (kW)"
              provenance={chartProv}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "AC Power (kW)" },
                yAxis: { type: "value", name: "Tj (°C)" },
                series: [{ type: "scatter", symbolSize: 5, itemStyle: { color: "#0047AB" }, data: ser.filter((r) => r.ac_power_kw != null && r.junction_temp_c != null).map((r) => [r.ac_power_kw, r.junction_temp_c]) }],
              }}
            />

            {/* 4. Tj vs DC Current */}
            <EChart
              title="4. IGBT Junction Temp (°C) vs DC Current (A)"
              provenance={chartProv}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "DC Current (A)" },
                yAxis: { type: "value", name: "Tj (°C)" },
                series: [{ type: "scatter", symbolSize: 5, itemStyle: { color: "#D97706" }, data: ser.filter((r) => r.dc_current_a != null && r.junction_temp_c != null).map((r) => [r.dc_current_a, r.junction_temp_c]) }],
              }}
            />

            {/* 5. Tj vs Ambient Temp */}
            <EChart
              title="5. IGBT Junction Temp (°C) vs Ambient Temp (°C)"
              provenance={chartProv}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "Ambient (°C)" },
                yAxis: { type: "value", name: "Tj (°C)" },
                series: [{ type: "scatter", symbolSize: 5, itemStyle: { color: "#82C8E5" }, data: ser.filter((r) => r.ambient_temp_c != null && r.junction_temp_c != null).map((r) => [r.ambient_temp_c, r.junction_temp_c]) }],
              }}
            />

            {/* 6. Heatsink vs Tj */}
            <EChart
              title="6. Heatsink Temp (°C) vs IGBT Junction Temp (°C)"
              provenance={chartProv}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "Heatsink (°C)" },
                yAxis: { type: "value", name: "Tj (°C)" },
                series: [{ type: "scatter", symbolSize: 5, itemStyle: { color: "#0F766E" }, data: ser.filter((r) => r.heatsink_temp_c != null && r.junction_temp_c != null).map((r) => [r.heatsink_temp_c, r.junction_temp_c]) }],
              }}
            />

            {/* 7. Losses vs Tj */}
            <EChart
              title="7. Estimated Losses (kW) vs IGBT Junction Temp (°C)"
              provenance={chartProv}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "Losses (kW)" },
                yAxis: { type: "value", name: "Tj (°C)" },
                series: [{ type: "scatter", symbolSize: 5, itemStyle: { color: "#B91C1C" }, data: ser.filter((r) => r.estimated_losses_kw != null && r.junction_temp_c != null).map((r) => [r.estimated_losses_kw, r.junction_temp_c]) }],
              }}
            />

            {/* 8. Thermal Condition vs Derating Events */}
            <EChart
              title="8. IGBT Thermal Condition vs Derating Percentage (%)"
              provenance={chartProv}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: sTimestamps },
                yAxis: [{ type: "value", name: "Tj (°C)" }, { type: "value", name: "Derate %" }],
                series: [
                  { name: "Tj (°C)", type: "line", showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C", width: 2 }, data: ser.map((r) => r.junction_temp_c) },
                  { name: "Derating (%)", type: "line", yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 1.8 }, data: ser.map((r) => r.derating_pct) },
                ],
              }}
            />

            {/* 9. Tj vs Efficiency */}
            <EChart
              title="9. IGBT Junction Temp (°C) vs Conversion Efficiency (%)"
              provenance={chartProv}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "value", name: "Tj (°C)" },
                yAxis: { type: "value", name: "Efficiency (%)", min: 85, max: 100 },
                series: [{ type: "scatter", symbolSize: 5, itemStyle: { color: "#4F46E5" }, data: ser.filter((r) => r.junction_temp_c != null && r.efficiency_pct != null).map((r) => [r.junction_temp_c, r.efficiency_pct]) }],
              }}
            />

            {/* 10. Rainflow Cycle Distribution */}
            <EChart
              title="10. Rainflow Thermal Cycle Distribution (ΔTj °C)"
              provenance={chartProv}
              option={{
                xAxis: { type: "value", name: "Mean Tj (°C)" },
                yAxis: { type: "value", name: "Swing ΔTj (°C)" },
                tooltip: { trigger: "item" },
                series: [{ type: "scatter", symbolSize: 8, itemStyle: { color: "#D97706" }, data: rainCycles.map((c: any) => [c.mean_c, c.range_c]) }],
              }}
            />
          </div>

          <div className="aegis-card space-y-2 p-4 text-xs">
            <div className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">C. Thermal Impact & Correlation vs Causation Analysis</div>
            {(imp.impact_findings || []).map((f: string, i: number) => (
              <p key={i} className="text-slate-600 dark:text-slate-300">• {f}</p>
            ))}
            <div className="flex flex-wrap gap-1.5 pt-2">
              {(imp.correlations || []).map((c: any) => (
                <Badge key={c.pair} tone="info">{c.pair}: r={c.pearson_r}</Badge>
              ))}
            </div>
          </div>
        </>
      )}

      <SectionHeader title="Data Requirements for Measured Thermal & Efficiency Validation" />
      <DataTable
        data={imp.data_requirements || []}
        pageSize={8}
        columns={[
          { accessorKey: "item", header: "Required Input", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "category", header: "Category" },
          { accessorKey: "why_required", header: "Why Required" },
          { accessorKey: "current_public_status", header: "Public Dataset Status" },
        ]}
      />

      <SectionHeader title="Thermal Model Applicability & Evidence Gates" />
      <DataTable
        data={d.thermal_applicability || []}
        pageSize={6}
        columns={[
          { accessorKey: "display_name", header: "Model Family" },
          { accessorKey: "applicability_status", header: "Status", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "missing_signals", header: "Missing Signals", cell: (c) => (c.getValue() as string[] || []).join(", ") || "None" },
          { accessorKey: "missing_config", header: "Missing Parameters", cell: (c) => (c.getValue() as string[] || []).join(", ") || "None" },
          { accessorKey: "reason", header: "Justification" },
        ]}
      />

      {(d.thermal_models || []).length > 0 && (
        <>
          <SectionHeader title="Thermal Model Comparison Leaderboard (SYNTHETIC_PROXY Track B)" />
          <DataTable
            data={d.thermal_models}
            pageSize={12}
            exportName="thermal_models_comparison"
            columns={[
              { accessorKey: "name", header: "Model" },
              { accessorKey: "category", header: "Family" },
              { accessorKey: "provenance", header: "Provenance", cell: (c) => <Badge tone="warn">{String(c.getValue())}</Badge> },
              { accessorKey: "mae", header: "MAE (°C)", cell: (c) => fmtNum(c.getValue() as number, 4) },
              { accessorKey: "rmse", header: "RMSE (°C)", cell: (c) => fmtNum(c.getValue() as number, 4) },
              { accessorKey: "r2", header: "R²", cell: (c) => fmtNum(c.getValue() as number, 4) },
              { accessorKey: "lifecycle", header: "Lifecycle" },
              { accessorKey: "limitations", header: "Limitations" },
            ]}
          />
        </>
      )}
    </div>
  );
}
