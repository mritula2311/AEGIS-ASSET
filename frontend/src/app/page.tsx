"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { fmtNum } from "@/lib/utils";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";

export default function ExecutiveOverviewPage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();
  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["overview", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/overview?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel label="Computing inverter derating, efficiency, and thermal engineering telemetry..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const k = d.kpis;
  const c = d.charts;
  const a = k.inverter_operating_condition;
  const b = k.current_derating;
  const eff = k.conversion_efficiency;
  const th = k.igbt_thermal_condition;
  const pred = k.predicted_derating;
  const al = k.engineering_alerts;
  const ph = k.parameter_health;
  const ai = k.ai_investigation_status;
  const assess = d.operating_assessment;

  const ts: any[] = c.engineering_ts || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));
  const effSim = eff.simulated_preview;
  const thSim = th.simulated_preview;

  const effSeries: any[] = c.efficiency_supported ? c.efficiency_ts || [] : c.simulated_efficiency_ts || [];
  const thermalSeries: any[] = th.supported ? ts : c.simulated_thermal_ts || [];
  const thermalTimestamps = thermalSeries.map((r) => String(r.timestamp || "").slice(0, 16));
  const tjLimit = th.supported ? c.tj_limit_c : c.simulated_tj_limit_c;

  const derEvs: any[] = c.derating_events_timeline || [];
  const contrib: any[] = c.contributing_parameters || [];
  const predTrace: any[] = c.predicted_vs_observed_derating || [];
  const irrRel: any[] = c.irradiance_temp_power || [];

  const condTone =
    a.operating_status === "Normal"
      ? "ok"
      : a.operating_status === "Derating Detected" || a.operating_status === "Thermal Risk"
        ? "crit"
        : "warn";

  const derateDisplay =
    !b.comparable || b.derating_pct == null
      ? "NOT COMPARABLE"
      : b.derating_pct <= 0
        ? `0.0% (${Math.abs(b.derating_pct).toFixed(1)}% above ref)`
        : `${b.derating_pct.toFixed(1)}%`;

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`PV Inverter Operating Overview · ${d.selected_inverter}`}
        subtitle="Derating detection, output power impact, conversion efficiency, IGBT thermal condition & evidence assessment"
        right={
          <div className="flex items-center gap-2">
            <Badge tone={condTone}>{a.operating_status}</Badge>
            <Badge tone="info">Decision-Support Only</Badge>
          </div>
        }
      />

      {/* 8 Engineering KPI Cards (A through H) */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="A. Inverter Operating Condition"
          value={`${a.selected_inverter} · ${a.operating_status}`}
          foot={`Last obs: ${String(a.last_observation || "N/A").slice(0, 16)} · Availability: ${fmtNum(a.data_availability_pct, 1)}% (${a.comparable_intervals?.toLocaleString() || 0} daytime)`}
          tone={condTone}
        />

        <KpiCard
          label="B. Current Derating"
          value={derateDisplay}
          foot={
            b.comparable
              ? `Actual ${fmtNum(b.actual_ac_kw, 2)} kW vs Exp ${fmtNum(b.expected_ac_kw, 2)} kW · Loss ${fmtNum(b.estimated_power_loss_kw, 2)} kW · Dur ${b.duration_minutes} min`
              : "Expected vs actual power not reliably comparable in current window"
          }
          tone={b.derating_pct != null && b.derating_pct >= 15 ? "crit" : b.derating_pct != null && b.derating_pct >= 8 ? "warn" : "ok"}
        />

        <KpiCard
          label="C. Conversion Efficiency"
          value={
            eff.supported
              ? `${fmtNum(eff.current_efficiency_pct, 2)}%`
              : effSim
                ? `~${fmtNum(effSim.current_efficiency_pct, 2)}% (SIM)`
                : "NOT AVAILABLE"
          }
          foot={
            eff.supported
              ? `Ref ${fmtNum(eff.expected_efficiency_pct, 2)}% · Dev ${eff.efficiency_deviation_pct >= 0 ? "+" : ""}${fmtNum(eff.efficiency_deviation_pct, 2)}% · Trend: ${eff.trend}`
              : effSim
                ? `SIMULATED FALLBACK (dc_power_kw absent) · Ref ${fmtNum(effSim.reference_efficiency_pct, 2)}% · Trend: ${effSim.trend_direction}`
                : "REQUIRED INPUT NOT PRESENT (dc_power_kw absent)"
          }
          tone={eff.supported ? (eff.efficiency_deviation_pct <= -2 ? "warn" : "ok") : "warn"}
        />

        <KpiCard
          label="D. IGBT Thermal Condition"
          value={
            th.supported
              ? `${fmtNum(th.junction_temp_c, 1)} °C`
              : thSim
                ? `~${fmtNum(thSim.latest_tj_c, 1)} °C (SIM)`
                : "NOT AVAILABLE"
          }
          foot={
            th.supported
              ? `${th.classification} · Headroom ${th.thermal_headroom_c != null ? `${fmtNum(th.thermal_headroom_c, 1)} °C` : "Unconfigured"} · Trend: ${th.trend}`
              : thSim
                ? `SIMULATED RC FALLBACK · Heatsink ~${fmtNum(thSim.latest_heatsink_c, 1)} °C · Headroom ~${fmtNum(thSim.thermal_headroom_c, 1)} °C`
                : `${th.classification} · ${th.validation_status}`
          }
          tone={th.thermal_risk === "HIGH" ? "crit" : th.supported || thSim ? "warn" : "warn"}
        />

        <KpiCard
          label="E. Predicted Derating"
          value={pred.supported ? `${fmtNum(pred.predicted_derating_pct, 1)}%` : "UNAVAILABLE"}
          foot={
            pred.supported
              ? `Horizon: 5-min lookahead · Loss ~${fmtNum(pred.expected_power_loss_kw, 2)} kW · MAE ${fmtNum(pred.mae_pct, 2)}%`
              : pred.reason || "Insufficient daytime history"
          }
          tone={pred.supported && pred.predicted_derating_pct >= 8 ? "warn" : "info"}
        />

        <KpiCard
          label="F. Engineering Alerts"
          value={`${al.total_active} Active`}
          foot={`Derating: ${al.derating_alerts} · Thermal: ${al.thermal_alerts} · Eff: ${al.efficiency_alerts} · Param: ${al.parameter_alerts} · DQ: ${al.data_quality_alerts}`}
          tone={al.total_active > 0 ? "warn" : "ok"}
        />

        <KpiCard
          label="G. Parameter Health"
          value={`${ph.monitored_parameters} / ${ph.total_catalog_parameters} Monitored`}
          foot={`Out-of-range: ${ph.outside_operating_range} · Abnormal trends: ${ph.abnormal_trend_parameters} · Simulated fallback: ${ph.unavailable_parameters}`}
          tone={ph.outside_operating_range > 0 || ph.abnormal_trend_parameters > 0 ? "warn" : "info"}
        />

        <KpiCard
          label="H. AI Investigation Status"
          value={`${ai.requiring_attention} Attention`}
          foot={`Confirmed: ${ai.confirmed_findings} · Further Inv Req: ${ai.further_investigation_required} · Pending Approvals: ${ai.pending_human_approvals}`}
          tone={ai.requiring_attention > 0 ? "warn" : "ok"}
        />
      </div>

      {/* 9 Priority Engineering Graphs with distinct multi-color series */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Graph 1: Actual vs Expected AC Power */}
        <EChart
          title="1. Actual AC Power vs Expected AC Power (kW)"
          provenance={b.expected_power_model || "MODEL_ESTIMATE"}
          height={295}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: timestamps },
            yAxis: { type: "value", name: "kW" },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              { name: "Actual AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: ts.map((r) => r.actual_ac_kw) },
              { name: "Expected AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: ts.map((r) => r.expected_ac_kw) },
            ],
          }}
        />

        {/* Graph 2: Derating Percentage over Time */}
        <EChart
          title="2. Derating Percentage Over Time (%)"
          provenance="DERIVED_FROM_MEASURED"
          height={295}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: timestamps },
            yAxis: { type: "value", name: "Derating %" },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              {
                name: "Derating (%)",
                type: "line",
                showSymbol: false,
                itemStyle: { color: "#0F766E" },
                lineStyle: { color: "#0F766E", width: 2 },
                areaStyle: { color: "rgba(130, 200, 229, 0.22)" },
                data: ts.map((r) => r.derating_pct),
              },
            ],
          }}
        />

        {/* Graph 3: Estimated Power Loss over Time */}
        <EChart
          title="3. Estimated Power Loss Over Time (kW)"
          provenance="DERIVED_FROM_MEASURED"
          height={295}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: timestamps },
            yAxis: { type: "value", name: "Loss (kW)", min: 0 },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              {
                name: "Estimated Loss (kW)",
                type: "line",
                showSymbol: false,
                itemStyle: { color: "#B91C1C" },
                lineStyle: { color: "#B91C1C", width: 1.8 },
                areaStyle: { color: "rgba(185, 28, 28, 0.20)" },
                data: ts.map((r) => r.power_loss_kw),
              },
            ],
          }}
        />

        {/* Graph 4: IGBT Junction Temperature vs Operating Time (Measured/Synthetic or Simulated Fallback) */}
        <EChart
          title="4. IGBT Junction, Heatsink & Ambient Temperature vs Time (°C)"
          provenance={th.supported ? th.classification : "SIMULATED FALLBACK — INPUTS ABSENT"}
          height={295}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: thermalTimestamps },
            yAxis: { type: "value", name: "°C" },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              { name: "IGBT Tj (°C)", type: "line" as const, showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C", width: 2 }, data: thermalSeries.map((r) => r.junction_temp_c) },
              { name: "Heatsink (°C)", type: "line" as const, showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", width: 1.8 }, data: thermalSeries.map((r) => r.heatsink_temp_c) },
              { name: "Ambient (°C)", type: "line" as const, showSymbol: false, itemStyle: { color: "#82C8E5" }, lineStyle: { color: "#82C8E5", width: 1.5 }, data: thermalSeries.map((r) => r.ambient_temp_c) },
              ...(tjLimit != null
                ? [{ name: `Ref Limit (${tjLimit} °C)`, type: "line" as const, showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { type: "dotted" as const, color: "#0047AB", width: 2 }, data: thermalTimestamps.map(() => tjLimit) }]
                : []),
            ],
          }}
        />

        {/* Graph 5: Conversion Efficiency over Time (Measured/Synthetic or Simulated Fallback) */}
        <EChart
          title="5. Conversion Efficiency Over Time (%)"
          provenance={c.efficiency_supported ? eff.status : "SIMULATED FALLBACK — DC POWER ABSENT"}
          height={295}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: effSeries.map((r) => String(r.timestamp || "").slice(0, 16)) },
            yAxis: { type: "value", name: "Eff (%)", min: 82, max: 100 },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              { name: "Efficiency (%)", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 2 }, data: effSeries.map((r) => r.efficiency_pct) },
              { name: "Reference Baseline (%)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", type: "dashed", width: 2 }, data: effSeries.map((r) => r.reference_efficiency_pct) },
            ],
          }}
        />

        {/* Graph 6: Irradiance, Ambient Temperature & AC Output Relationship */}
        <EChart
          title="6. Irradiance, Ambient Temp (°C) & AC Output Relationship"
          provenance={d.provenance}
          height={295}
          option={{
            tooltip: { trigger: "item" },
            xAxis: { type: "value", name: "Irradiance (W/m²)" },
            yAxis: { type: "value", name: "AC Power (kW)" },
            visualMap: {
              min: 10,
              max: 42,
              dimension: 2,
              orient: "horizontal",
              left: "center",
              top: 2,
              text: ["High Ta °C", "Low Ta"],
              inRange: { color: ["#6D8196", "#82C8E5", "#0047AB", "#D97706"] },
            },
            series: [
              {
                name: "AC Output vs Irradiance & Ta",
                type: "scatter",
                symbolSize: 5,
                data: irrRel.map((r) => [r.irradiance_wm2, r.ac_power_kw, r.ambient_temp_c ?? 25]),
              },
            ],
          }}
        />

        {/* Graph 7: Derating Severity & Energy Loss Timeline (distinct color per severity + distinct loss line) */}
        <EChart
          title="7. Derating Events Severity & Energy Loss Timeline"
          provenance="DERIVED_FROM_MEASURED"
          height={295}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: derEvs.map((e) => `${e.event_id} (${String(e.start).slice(5, 16)})`), axisLabel: { rotate: 25, fontSize: 9 } },
            yAxis: [{ type: "value", name: "Peak Derate %" }, { type: "value", name: "Loss (kWh)" }],
            series: [
              {
                name: "Peak Derating (%)",
                type: "bar",
                data: derEvs.map((e) => ({
                  value: e.peak_derating_pct,
                  itemStyle: {
                    color: e.severity === "HIGH" ? "#B91C1C" : e.severity === "MEDIUM" ? "#D97706" : "#0047AB",
                    borderRadius: [4, 4, 0, 0],
                  },
                })),
              },
              {
                name: "Energy Loss (kWh)",
                type: "line",
                yAxisIndex: 1,
                itemStyle: { color: "#82C8E5" },
                lineStyle: { color: "#82C8E5", width: 2 },
                data: derEvs.map((e) => e.energy_loss_kwh),
              },
            ],
          }}
        />

        {/* Graph 8: Top Contributing Parameters (distinct bar colors per parameter) */}
        <EChart
          title="8. Top Contributing Parameters (Correlation with Derating)"
          provenance="DERIVED_FROM_MEASURED"
          height={295}
          option={{
            xAxis: { type: "value", min: -1, max: 1, name: "Pearson r" },
            yAxis: { type: "category", data: contrib.map((r) => r.display_name), axisLabel: { fontSize: 10 } },
            series: [
              {
                name: "Correlation with Next-Step Derating",
                type: "bar",
                data: contrib.map((r, i) => ({
                  value: r.derating_correlation,
                  itemStyle: { color: AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length], borderRadius: 4 },
                })),
              },
            ],
          }}
        />
      </div>

      {/* Graph 9: Predicted vs Observed Derating */}
      <EChart
        title="9. Chronological Predicted vs Observed Derating (%)"
        provenance={pred.supported ? "Chronological Forward Holdout" : "UNAVAILABLE"}
        height={285}
        option={{
          legend: { top: 4 },
          xAxis: { type: "category", data: predTrace.map((r) => String(r.timestamp || "").slice(0, 16)) },
          yAxis: { type: "value", name: "Derating %" },
          dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
          series: [
            { name: "Observed Derating (%)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: predTrace.map((r) => r.observed_derating_pct) },
            { name: "Predicted Derating (%)", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: predTrace.map((r) => r.predicted_derating_pct) },
          ],
        }}
      />

      {/* Current Operating Assessment */}
      <div className="aegis-card space-y-3 p-5 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6D8196]/35 pb-2">
          <h3 className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">Current Operating Assessment (Plain-Language Engineering Brief)</h3>
          <div className="flex gap-2">
            <Link href="/derating" className="rounded bg-[#0047AB] px-3 py-1 text-[11px] font-semibold text-white hover:bg-[#00398A]">Open Derating Analysis</Link>
            <Link href="/investigations" className="rounded border border-[#6D8196]/50 px-3 py-1 text-[11px] font-semibold text-[#82C8E5] hover:border-[#82C8E5]">Launch AI Investigation</Link>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div><strong className="text-slate-800 dark:text-[#82C8E5]">What is happening:</strong><p className="mt-0.5 text-slate-600 dark:text-slate-300">{assess.what_is_happening}</p></div>
          <div><strong className="text-slate-800 dark:text-[#82C8E5]">Which parameters are changing:</strong><p className="mt-0.5 text-slate-600 dark:text-slate-300">{assess.which_parameters_are_changing}</p></div>
          <div><strong className="text-slate-800 dark:text-[#82C8E5]">Likely physical mechanism:</strong><p className="mt-0.5 text-slate-600 dark:text-slate-300">{assess.likely_mechanism}</p></div>
          <div><strong className="text-slate-800 dark:text-[#82C8E5]">Estimated engineering impact:</strong><p className="mt-0.5 text-slate-600 dark:text-slate-300">{assess.estimated_impact}</p></div>
          <div><strong className="text-slate-800 dark:text-[#82C8E5]">Supporting evidence:</strong><p className="mt-0.5 text-slate-600 dark:text-slate-300">{assess.supporting_evidence}</p></div>
          <div><strong className="text-slate-800 dark:text-amber-300">What is not yet known:</strong><p className="mt-0.5 text-amber-700 dark:text-amber-300">{assess.what_is_not_yet_known}</p></div>
        </div>
        <AlertBanner tone="info" title="Recommended Engineering Next Step" message={assess.recommended_investigation} />
      </div>
    </div>
  );
}
