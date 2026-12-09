"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone, fmtNum, provenanceTone } from "@/lib/utils";

export default function PerformanceAnalyticsPage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();

  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["perf", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/performance?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel label="Computing electrical & operational analytics from backend..." />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const d = q.data;
  const ts: any[] = d.timeseries || [];
  const prov = d.provenance || "UNKNOWN";
  const has = (col: string) => (d.available_signals || []).includes(col);

  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Performance Analytics & Derating Event Attribution"
        subtitle={`Inverter-level performance, derating episodes, power losses & efficiency impact · Dataset: ${datasetId} (${fmtNum(d.row_count, 0)} intervals)`}
        right={<Badge tone={provenanceTone(prov)}>{prov}</Badge>}
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <KpiCard label="Operating Status" value={d.derating_summary?.operating_status || "Pending"} foot={d.derating_summary?.expected_power_model || "N/A"} />
        <KpiCard label="Derating Events" value={d.derating_summary?.event_count ?? 0} foot={`${fmtNum(d.derating_summary?.total_event_energy_loss_kwh, 1)} kWh lost`} tone={(d.derating_summary?.event_count ?? 0) > 0 ? "warn" : "ok"} />
        <KpiCard
          label="Conversion Efficiency"
          value={d.efficiency_summary?.supported ? `${fmtNum(d.efficiency_summary.current_efficiency_pct, 2)}%` : "NOT AVAILABLE"}
          foot={d.efficiency_summary?.supported ? `Trend: ${d.efficiency_summary.trend_direction}` : "Requires DC + AC power"}
        />
        <KpiCard
          label="Forecast MAE (Chrono)"
          value={d.derating_prediction?.supported ? `${fmtNum(d.derating_prediction.chronological_mae_pct, 2)}%` : "Unavailable"}
          foot={d.derating_prediction?.supported ? `R² = ${d.derating_prediction.chronological_r2}` : "Needs >= 80 comparable steps"}
        />
        <KpiCard label="Mean Daytime Derate" value={d.derating_summary?.mean_daytime_derating_pct != null ? `${fmtNum(d.derating_summary.mean_daytime_derating_pct, 2)}%` : "N/A"} foot="Clipped >= 0%" />
      </div>

      {(d.unavailable_signals || []).length > 0 && (
        <AlertBanner
          tone="warn"
          title="Unavailable Signals Explicitly Excluded (No Fabrication)"
          message={`Absent in ${datasetId}: ${d.unavailable_signals.join(", ")}. Associated charts are suppressed rather than filled with assumed defaults.`}
        />
      )}

      {/* Time-series Grid */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <EChart
          title="AC Active Power vs Time (kW) & Hybrid Expected"
          provenance={prov}
          option={{
            legend: { top: 6 },
            xAxis: { type: "category", data: timestamps },
            yAxis: { type: "value", name: "kW" },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 16 }],
            series: [
              { name: "Measured AC Power (kW)", type: "line" as const, showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: ts.map((r) => r.ac_power_kw) },
              ...(ts.some((r) => r.pred_power_hybrid !== undefined)
                ? [{ name: "Hybrid Expected (kW)", type: "line" as const, showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed" as const, width: 2 }, data: ts.map((r) => r.pred_power_hybrid) }]
                : []),
            ],
          }}
        />

        {has("dc_power_kw") ? (
          <EChart
            title="DC Bus Power & Conversion Efficiency (%)"
            provenance={prov}
            option={{
              legend: { top: 6 },
              xAxis: { type: "category", data: timestamps },
              yAxis: [{ type: "value", name: "kW" }, { type: "value", name: "%", min: 80, max: 102 }],
              series: [
                { name: "DC Power (kW)", type: "line", showSymbol: false, data: ts.map((r) => r.dc_power_kw) },
                { name: "Efficiency (%)", type: "line", yAxisIndex: 1, showSymbol: false, data: ts.map((r) => r.efficiency_pct) },
              ],
            }}
          />
        ) : (
          <EChart
            title="Prediction Residuals (Actual - Hybrid Expected, kW)"
            provenance="MODEL_ESTIMATE"
            option={{
              xAxis: { type: "category", data: timestamps },
              yAxis: { type: "value", name: "Residual (kW)" },
              series: [
                { name: "Residual (kW)", type: "line", showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C" }, data: ts.map((r) => r.cpdu_residual) },
              ],
            }}
          />
        )}

        {has("irradiance_wm2") && (
          <EChart
            title="Irradiance vs AC Power Characteristic Curve"
            provenance={prov}
            option={{
              tooltip: { trigger: "item" },
              xAxis: { type: "value", name: "W/m²" },
              yAxis: { type: "value", name: "AC kW" },
              series: [
                {
                  type: "scatter",
                  symbolSize: 5,
                  itemStyle: { color: "#0F766E" },
                  data: ts.filter((r) => r.irradiance_wm2 != null && r.ac_power_kw != null).map((r) => [r.irradiance_wm2, r.ac_power_kw]),
                },
              ],
            }}
          />
        )}

        {has("ambient_temp_c") && (
          <EChart
            title="Ambient Temperature (°C) vs AC Power (kW)"
            provenance={prov}
            option={{
              tooltip: { trigger: "item" },
              xAxis: { type: "value", name: "°C" },
              yAxis: { type: "value", name: "AC kW" },
              series: [
                {
                  type: "scatter",
                  symbolSize: 5,
                  data: ts.filter((r) => r.ambient_temp_c != null && r.ac_power_kw != null).map((r) => [r.ambient_temp_c, r.ac_power_kw]),
                },
              ],
            }}
          />
        )}

        {has("dc_voltage_v") && has("dc_current_a") && (
          <EChart
            title="DC Voltage (V) & Current (A) Trajectory"
            provenance={prov}
            option={{
              legend: { top: 6 },
              xAxis: { type: "category", data: timestamps },
              yAxis: [{ type: "value", name: "V" }, { type: "value", name: "A" }],
              series: [
                { name: "DC Voltage (V)", type: "line", showSymbol: false, data: ts.map((r) => r.dc_voltage_v) },
                { name: "DC Current (A)", type: "line", yAxisIndex: 1, showSymbol: false, data: ts.map((r) => r.dc_current_a) },
              ],
            }}
          />
        )}

        {has("power_factor") && (
          <EChart
            title="AC Power Factor vs Time"
            provenance={prov}
            option={{
              xAxis: { type: "category", data: timestamps },
              yAxis: { type: "value", name: "PF", min: 0.7, max: 1.05 },
              series: [{ name: "Power Factor", type: "line", showSymbol: false, data: ts.map((r) => r.power_factor) }],
            }}
          />
        )}
      </div>

      {/* Aggregations, Distributions, Correlations */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <EChart
          title="Daily Energy Generation (kWh)"
          provenance="DERIVED_FROM_MEASURED"
          height={280}
          option={{
            xAxis: { type: "category", data: (d.daily_generation || []).slice(-60).map((r: any) => `${r.date} (${r.inverter_id})`), axisLabel: { rotate: 30, fontSize: 9 } },
            yAxis: { type: "value", name: "kWh" },
            series: [{ type: "bar", data: (d.daily_generation || []).slice(-60).map((r: any) => r.energy_kwh) }],
          }}
        />
        <EChart
          title="AC Power Output Distribution"
          provenance={prov}
          height={280}
          option={{
            xAxis: { type: "category", data: (d.power_histogram || []).map((r: any) => r.bin), axisLabel: { rotate: 30, fontSize: 9 } },
            yAxis: { type: "value", name: "Intervals" },
            series: [{ type: "bar", data: (d.power_histogram || []).map((r: any) => r.count) }],
          }}
        />
        <EChart
          title="Residual Distribution (CPDU)"
          provenance="MODEL_ESTIMATE"
          height={280}
          option={{
            xAxis: { type: "category", data: (d.residual_histogram || []).map((r: any) => r.bin), axisLabel: { rotate: 30, fontSize: 9 } },
            yAxis: { type: "value", name: "Count" },
            series: [{ type: "bar", data: (d.residual_histogram || []).map((r: any) => r.count) }],
          }}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <EChart
          title="Signal Correlation Heatmap"
          provenance={prov}
          height={340}
          option={{
            tooltip: { position: "top" },
            xAxis: { type: "category", data: d.correlation_columns || [], axisLabel: { rotate: 20, fontSize: 10 } },
            yAxis: { type: "category", data: d.correlation_columns || [], axisLabel: { fontSize: 10 } },
            visualMap: { min: -1, max: 1, orient: "horizontal", left: "center", bottom: 0 },
            series: [
              {
                type: "heatmap",
                label: { show: true, fontSize: 9 },
                data: (d.correlation_matrix || []).map((c: any) => [c.x, c.y, c.corr]),
              },
            ],
          }}
        />
        <div className="space-y-4">
          <DataTable
            data={d.per_inverter || []}
            pageSize={6}
            exportName="per_inverter_performance"
            columns={[
              { accessorKey: "inverter_id", header: "Inverter" },
              { accessorKey: "rows", header: "Intervals" },
              { accessorKey: "mean_ac_kw", header: "Mean AC (kW)" },
              { accessorKey: "p95_ac_kw", header: "P95 AC (kW)" },
              { accessorKey: "specific_yield_kw_m2", header: "Specific Yield (kW/m²)" },
            ]}
          />
          <DataTable
            data={d.operating_regimes || []}
            pageSize={5}
            columns={[
              { accessorKey: "regime", header: "Operating Regime" },
              { accessorKey: "count", header: "Count" },
              { accessorKey: "mean_ac_kw", header: "Mean AC (kW)" },
              { accessorKey: "mean_residual", header: "Mean |Residual|" },
            ]}
          />
        </div>
      </div>
      <SectionHeader
        title="Sustained Derating Events Table"
        subtitle="Chronological derating windows with discriminated mechanisms, lost energy, thermal status & evidence classification"
      />
      <DataTable
        data={d.derating_events || []}
        pageSize={10}
        exportName={`aegis_performance_derating_events_${datasetId}`}
        columns={[
          { accessorKey: "event_id", header: "Event", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "inverter_id", header: "Inverter" },
          { accessorKey: "start", header: "Start", cell: (c) => String(c.getValue()).slice(0, 16) },
          { accessorKey: "end", header: "End", cell: (c) => String(c.getValue()).slice(0, 16) },
          { accessorKey: "duration_minutes", header: "Duration (min)" },
          { accessorKey: "mean_derating_pct", header: "Derating %", cell: (c) => `${c.getValue()}%` },
          { accessorKey: "mean_power_loss_kw", header: "Power Loss (kW)" },
          { accessorKey: "thermal_status", header: "Thermal Status" },
          { accessorKey: "likely_contributors", header: "Likely Contributors" },
          { accessorKey: "evidence", header: "Evidence", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
        ]}
      />
    </div>
  );
}

