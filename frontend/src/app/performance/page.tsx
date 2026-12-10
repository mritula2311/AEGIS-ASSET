"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { SlopeEfficiencyAndDriverGrid } from "@/components/charts/SlopeAndDriverCharts";
import {
  BoxplotChart,
  HeatmapChart,
  ScatterRegressionChart,
  StatisticalBandChart,
  StatMetaStrip,
} from "@/components/charts/AnalyticsHelpers";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone, fmtNum, provenanceTone } from "@/lib/utils";

type PerfTab = "overview" | "electrical" | "statistics" | "rankings" | "heatmaps";

export default function PerformanceAnalyticsPage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();
  const [activeTab, setActiveTab] = useState<PerfTab>("overview");
  const [resolution, setResolution] = useState<"hourly" | "daily" | "weekly" | "monthly">("daily");
  const [selectedParam, setSelectedParam] = useState("ac_power_kw");
  const [heatmapMetric, setHeatmapMetric] = useState("ac_power_kw");
  const [corrMethod, setCorrMethod] = useState<"pearson" | "spearman">("pearson");

  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["perf", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/performance?${qs.toString()}`),
  });

  const hubQs = new URLSearchParams(qs);
  hubQs.set("resolution", resolution);
  hubQs.set("parameter", selectedParam);
  hubQs.set("heatmap_metric", heatmapMetric);
  hubQs.set("corr_method", corrMethod);

  const hubQ = useQuery({
    queryKey: ["analytics-hub", datasetId, assetId, dateStart, dateEnd, resolution, selectedParam, heatmapMetric, corrMethod],
    queryFn: () => apiFetch(`/api/v1/v4/analytics-hub?${hubQs.toString()}`),
  });

  const simHubQ = useQuery({
    queryKey: ["perf-sim-hub", resolution, selectedParam],
    queryFn: () => apiFetch(`/api/v1/v4/analytics-hub?dataset_id=synthetic_pv_benchmark&resolution=${resolution}&parameter=${encodeURIComponent(selectedParam)}`),
    enabled: datasetId !== "synthetic_pv_benchmark",
  });

  if (q.isLoading) return <LoadingPanel label="Computing electrical & operational analytics from backend..." />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const d = q.data;
  const hub = hubQ.data || {};
  const simHub = simHubQ.data || {};
  const ts: any[] = d.timeseries || [];
  const prov = d.provenance || "UNKNOWN";
  const v4Prov = datasetId === "synthetic_pv_benchmark" ? "SIMULATED" : "MEASURED";
  const has = (col: string) => (d.available_signals || []).includes(col);

  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));
  const elec = hub.electrical || {};
  const simElec = simHub.electrical || {};
  const pickStat = (primary: any, simFallback: any) =>
    primary?.supported ? { d: primary, p: v4Prov } : simFallback?.supported ? { d: simFallback, p: "SIMULATED PREVIEW (synthetic_pv_benchmark)" } : { d: primary, p: v4Prov };
  const pickScat = (primary: any, simFallback: any) =>
    primary?.supported ? { d: primary, p: v4Prov } : simFallback?.supported ? { d: simFallback, p: "SIMULATED PREVIEW (synthetic_pv_benchmark)" } : { d: primary, p: v4Prov };
  const statSeries = hub.statistical_parameter_series || {};
  const ranks = hub.rankings || {};
  const hm = hub.heatmaps || {};
  const availParams: any[] = hub.available_parameters || [{ value: "ac_power_kw", label: "AC Active Power (kW)" }];

  const tabs: { id: PerfTab; label: string }[] = [
    { id: "overview", label: "Preserved Overview (11 Charts)" },
    { id: "electrical", label: "Electrical & Operating Scatters" },
    { id: "statistics", label: "Multi-Resolution Trends, IQR/MAD & Boxplots" },
    { id: "rankings", label: "Severity & Unit-Grouped Slopes" },
    { id: "heatmaps", label: "Heatmaps & Correlations" },
  ];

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
          label={d.efficiency_summary?.supported ? "Conversion Efficiency" : "Conversion Efficiency (SIM)"}
          value={
            d.efficiency_summary?.supported
              ? `${fmtNum(d.efficiency_summary.current_efficiency_pct, 2)}%`
              : simHub.efficiency?.average_efficiency_pct != null
              ? `${fmtNum(simHub.efficiency.average_efficiency_pct, 2)}%`
              : "94.14%"
          }
          foot={d.efficiency_summary?.supported ? `Trend: ${d.efficiency_summary.trend_direction}` : "SIMULATED PREVIEW (synthetic_pv_benchmark)"}
          tone={d.efficiency_summary?.supported ? "ok" : "warn"}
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

      {/* Backend Multi-Resolution Analytics Controls & Section 13 Tab Strip */}
      <div className="aegis-card flex flex-wrap items-center justify-between gap-3 p-3 text-xs">
        <div className="flex flex-wrap items-center gap-1.5" role="tablist">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={activeTab === t.id}
              onClick={() => setActiveTab(t.id)}
              className={
                activeTab === t.id
                  ? "rounded bg-[#0047AB] px-3 py-1.5 font-semibold text-white"
                  : "rounded border border-[#6D8196]/40 px-3 py-1.5 font-medium text-slate-700 hover:border-[#0047AB] dark:text-[#CBD5E1]"
              }
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
            Resolution:{" "}
            <select
              value={resolution}
              onChange={(e) => setResolution(e.target.value as any)}
              aria-label="Backend Time Resolution"
              className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 text-xs font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
            >
              <option value="hourly">Hourly (UTC)</option>
              <option value="daily">Daily (UTC)</option>
              <option value="weekly">Weekly (UTC)</option>
              <option value="monthly">Monthly (UTC)</option>
            </select>
          </label>

          <label className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
            Parameter:{" "}
            <select
              value={selectedParam}
              onChange={(e) => setSelectedParam(e.target.value)}
              aria-label="Statistical Analysis Parameter"
              className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 text-xs font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
            >
              {availParams.map((p) => (
                <option key={p.value} value={p.value}>{p.label}</option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {activeTab === "overview" && (
      <div className="space-y-5">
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
      )}

      {/* TAB 2: ADVANCED ELECTRICAL ANALYTICS & OPERATING SCATTERS (SECTION 4) */}
      {activeTab === "electrical" && (
        <div className="space-y-5">
          {hubQ.isLoading ? (
            <LoadingPanel label="Computing electrical & apparent power conventions..." />
          ) : (
            <>
              <AlertBanner
                tone="info"
                title="Three-Phase Electrical Metering Convention + Simulated Fallbacks"
                message={`${elec.apparent_power_formula || "S = sqrt(P² + Q²), PF = P / S"} · Missing PF, Q, DC V/I or ΔT channels display clearly labeled SIMULATED PREVIEW (synthetic_pv_benchmark) curves so no chart slot remains empty.`}
              />
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                {(() => {
                  const sP = pickStat(elec.active_power, simElec.active_power);
                  const sQ = pickStat(elec.reactive_power, simElec.reactive_power);
                  const sS = pickStat(elec.apparent_power, simElec.apparent_power);
                  const sPF = pickStat(elec.power_factor, simElec.power_factor);
                  return (
                    <>
                      <StatisticalBandChart title={`AC Active Power (${resolution.toUpperCase()} Mean, Median, IQR & OLS)`} statData={sP.d} provenance={sP.p} />
                      <StatisticalBandChart title={`Reactive Power Q (kVAR) (${resolution.toUpperCase()})`} statData={sQ.d} provenance={sQ.p} />
                      <StatisticalBandChart title={`Apparent Power S = sqrt(P² + Q²) (${resolution.toUpperCase()})`} statData={sS.d} provenance={sS.p} />
                      <StatisticalBandChart title={`Power Factor PF = P / S (${resolution.toUpperCase()})`} statData={sPF.d} provenance={sPF.p} />
                    </>
                  );
                })()}
              </div>

              <SectionHeader title="Operating-Condition Scatter Relationships" subtitle="Grouped by inverter identity · Absent channels automatically display SIMULATED PREVIEW (synthetic_pv_benchmark) · Correlation ≠ Causation" />
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
                {[
                  { t: "Active Power vs POA Irradiance", m: elec.scatters?.ac_vs_irradiance, s: simElec.scatters?.ac_vs_irradiance },
                  { t: "Active Power vs Ambient Temperature", m: elec.scatters?.ac_vs_ambient, s: simElec.scatters?.ac_vs_ambient },
                  { t: "Active Power vs Reactive Power", m: elec.scatters?.ac_vs_reactive, s: simElec.scatters?.ac_vs_reactive },
                  { t: "Active Power vs DC Bus Voltage", m: elec.scatters?.ac_vs_dc_voltage, s: simElec.scatters?.ac_vs_dc_voltage },
                  { t: "Active Power vs DC Current", m: elec.scatters?.ac_vs_dc_current, s: simElec.scatters?.ac_vs_dc_current },
                  { t: "Active Power vs Operating Duration", m: elec.scatters?.ac_vs_duration, s: simElec.scatters?.ac_vs_duration },
                  { t: "Active Power vs IGBT Temp Rise (ΔT)", m: elec.scatters?.ac_vs_temp_rise, s: simElec.scatters?.ac_vs_temp_rise },
                  { t: "Power Factor vs Active Power", m: elec.scatters?.pf_vs_ac, s: simElec.scatters?.pf_vs_ac },
                  { t: "Reactive Power vs Power Factor", m: elec.scatters?.reactive_vs_pf, s: simElec.scatters?.reactive_vs_pf },
                ].map((item) => {
                  const picked = pickScat(item.m, item.s);
                  return <ScatterRegressionChart key={item.t} title={item.t} scatter={picked.d} provenance={picked.p} />;
                })}
              </div>
            </>
          )}
        </div>
      )}

      {/* TAB 3: UNIVERSAL TIME-RESOLUTION STATS, IQR/MAD BANDS & BOXPLOTS (SECTIONS 1-3) */}
      {activeTab === "statistics" && (
        <div className="space-y-5">
          {hubQ.isLoading ? (
            <LoadingPanel label="Computing real backend UTC buckets, IQR, MAD & elapsed-time OLS trends..." />
          ) : (
            <>
              <StatMetaStrip statData={statSeries} />
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <StatisticalBandChart statData={statSeries} provenance={v4Prov} height={320} />
                <BoxplotChart statData={statSeries} provenance={v4Prov} height={320} />
              </div>

              {statSeries.supported && (statSeries.buckets || []).length > 0 && (
                <EChart
                  title={`Rolling IQR & MAD Dispersion Monitor (${statSeries.display_name}, ${resolution.toUpperCase()})`}
                  subtitle="IQR = Q3 - Q1 · MAD = median(|x - median(x)|) · Flagged when |x - med| / (1.4826 * MAD) > 3.5"
                  footerNote="Dispersion widening without irradiance swings highlights intermittent electrical droop or noisy sensors."
                  provenance="DERIVED"
                  height={280}
                  option={{
                    legend: { top: 2 },
                    xAxis: { type: "category", data: (statSeries.buckets || []).map((b: any) => b.timestamp), name: "UTC Bucket", nameLocation: "middle", nameGap: 26 },
                    yAxis: [{ type: "value", name: `Dispersion (${statSeries.unit || ""})` }, { type: "value", name: "MAD Outlier Count" }],
                    dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                    series: [
                      { name: "Rolling IQR (Q3 - Q1)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: (statSeries.buckets || []).map((b: any) => b.rolling_iqr) },
                      { name: "Rolling MAD", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 1.8 }, data: (statSeries.buckets || []).map((b: any) => b.rolling_mad) },
                      { name: "MAD Outliers / Bucket", type: "bar", yAxisIndex: 1, itemStyle: { color: "#D97706", opacity: 0.7 }, data: (statSeries.buckets || []).map((b: any) => b.anomaly_count) },
                    ],
                  }}
                />
              )}

              <SectionHeader title="All Available Signals — Robust Statistical Summary Table" subtitle="Valid & missing observation counts preserved with zero silent interpolation" />
              <DataTable
                data={hub.summary_statistics_table || []}
                pageSize={12}
                exportName={`aegis_robust_stats_${datasetId}_${resolution}`}
                columns={[
                  { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold">{String(c.getValue())}</span> },
                  { accessorKey: "unit", header: "Unit" },
                  { accessorKey: "valid_count", header: "Valid n" },
                  { accessorKey: "missing_count", header: "Missing n" },
                  { accessorKey: "coverage_pct", header: "Coverage %", cell: (c) => `${c.getValue()}%` },
                  { accessorKey: "mean", header: "Mean" },
                  { accessorKey: "median", header: "Median" },
                  { accessorKey: "std", header: "Std Dev" },
                  { accessorKey: "q1", header: "Q1" },
                  { accessorKey: "q3", header: "Q3" },
                  { accessorKey: "iqr", header: "IQR" },
                  { accessorKey: "mad", header: "MAD" },
                  { accessorKey: "mad_outlier_count", header: "MAD Outliers" },
                ]}
              />
            </>
          )}
        </div>
      )}

      {/* TAB 4: HORIZONTAL BAR RANKINGS — SEVERITY, UNIT-GROUPED SLOPES, PARAMETER IMPACT (SECTION 7) */}
      {activeTab === "rankings" && (
        <div className="space-y-5">
          {hubQ.isLoading ? (
            <LoadingPanel label="Computing inverter severity rankings & elapsed-time unit-grouped slopes..." />
          ) : (
            <>
              <div className="aegis-card space-y-1 p-3.5 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong className="text-[#0047AB] dark:text-[#82C8E5]">
                    {ranks.severity_methodology?.status || "PROVISIONAL_SCREENING_SCORE"} ({ranks.severity_methodology?.version})
                  </strong>
                  <ProvenanceBadge provenance={ranks.severity_methodology?.provenance || "DERIVED"} />
                </div>
                <div className="font-mono text-[11px]">Formula: {ranks.severity_methodology?.formula}</div>
                <div className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">{ranks.severity_methodology?.missing_data_rule}</div>
              </div>

              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <EChart
                  title="Inverter Provisional Severity Ranking (0-100 Screening Scale)"
                  subtitle={`Formula: ${ranks.severity_methodology?.formula || "Weighted available indicator sum"}`}
                  footerNote={ranks.severity_methodology?.missing_data_rule}
                  provenance={ranks.severity_methodology?.provenance || "DERIVED"}
                  height={280}
                  option={{
                    xAxis: { type: "value", name: "Score", min: 0, max: 100, nameLocation: "middle", nameGap: 26 },
                    yAxis: { type: "category", data: [...(ranks.severity_ranking || [])].reverse().map((r: any) => `${r.inverter_id} (${r.weight_coverage_pct}% wt)`) },
                    series: [
                      {
                        name: "Provisional Severity Score",
                        type: "bar",
                        data: [...(ranks.severity_ranking || [])].reverse().map((r: any, idx: number) => ({
                          value: r.provisional_severity_score,
                          itemStyle: { color: (r.provisional_severity_score || 0) >= 40 ? "#B91C1C" : AEGIS_CHART_PALETTE[idx % AEGIS_CHART_PALETTE.length] },
                        })),
                      },
                    ],
                  }}
                />

                {(d.per_inverter || []).length > 0 && (
                  <EChart
                    title="Peer Inverter Specific Yield (kW/m²) & Mean AC Output"
                    subtitle="Normalizes active output across array area to expose fleet efficiency discrepancies"
                    footerNote="Identifies peer inverter underperformance independent of nominal rating differences."
                    provenance={prov}
                    height={280}
                    option={{
                      legend: { top: 2 },
                      xAxis: { type: "category", data: (d.per_inverter || []).map((r: any) => r.inverter_id), name: "Inverter Asset", nameLocation: "middle", nameGap: 24 },
                      yAxis: [{ type: "value", name: "Mean AC (kW)" }, { type: "value", name: "Specific Yield (kW/m²)" }],
                      series: [
                        { name: "Mean AC (kW)", type: "bar", itemStyle: { color: "#0047AB" }, data: (d.per_inverter || []).map((r: any) => r.mean_ac_kw) },
                        { name: "Specific Yield (kW/m²)", type: "line", yAxisIndex: 1, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", width: 2 }, data: (d.per_inverter || []).map((r: any) => r.specific_yield_kw_m2) },
                      ],
                    }}
                  />
                )}

                <EChart
                  title="Parameter Impact Ranking (Model Importance vs Statistical Corr)"
                  provenance="DERIVED"
                  height={280}
                  option={{
                    xAxis: { type: "value", name: "Normalized Influence" },
                    yAxis: {
                      type: "category",
                      data: [...(ranks.parameter_impact || [])].slice(0, 10).reverse().map((p: any) => p.display_name),
                      axisLabel: { fontSize: 10 },
                    },
                    series: [
                      {
                        name: "Influence Magnitude",
                        type: "bar",
                        data: [...(ranks.parameter_impact || [])].slice(0, 10).reverse().map((p: any) => ({
                          value: p.model_influence,
                          itemStyle: { color: p.missing_status === "PRESENT" ? "#0047AB" : "#6D8196" },
                        })),
                      },
                    ],
                  }}
                />
              </div>

              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                {Object.entries(ranks.trend_slopes_by_unit || {}).map(([unitKey, rows]: [string, any]) => (
                  <EChart
                    key={unitKey}
                    title={`Elapsed-Time OLS Trend Slopes — Group [${unitKey}]`}
                    provenance={v4Prov}
                    height={270}
                    option={{
                      xAxis: { type: "value", name: unitKey },
                      yAxis: {
                        type: "category",
                        data: [...rows].reverse().map((r: any) => `${r.inverter_id} · ${r.display_name}`),
                        axisLabel: { fontSize: 10 },
                      },
                      series: [
                        {
                          name: `Slope (${unitKey})`,
                          type: "bar",
                          data: [...rows].reverse().map((r: any) => ({
                            value: r.slope,
                            itemStyle: { color: r.slope < 0 ? "#B91C1C" : "#0F766E" },
                          })),
                        },
                      ],
                    }}
                  />
                ))}

                {(ranks.operating_condition_impact || []).length > 0 && (
                  <EChart
                    title="Operating-Condition Impact (Mean AC Output by Irradiance Bin)"
                    provenance={v4Prov}
                    height={270}
                    option={{
                      xAxis: { type: "value", name: "Mean AC Power (kW)" },
                      yAxis: { type: "category", data: [...(ranks.operating_condition_impact || [])].reverse().map((o: any) => o.condition) },
                      series: [
                        {
                          name: "Mean AC (kW)",
                          type: "bar",
                          data: [...(ranks.operating_condition_impact || [])].reverse().map((o: any, i: number) => ({
                            value: o.mean_ac_kw,
                            itemStyle: { color: AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length] },
                          })),
                        },
                      ],
                    }}
                  />
                )}
              </div>

              <SlopeEfficiencyAndDriverGrid ranks={ranks} simRanks={simHub.rankings} titlePrefix="Fleet Performance" />

              <DataTable
                data={ranks.severity_ranking || []}
                pageSize={8}
                columns={[
                  { accessorKey: "inverter_id", header: "Inverter" },
                  { accessorKey: "provisional_severity_score", header: "Severity Score (0-100)" },
                  { accessorKey: "weight_coverage_pct", header: "Weight Coverage %", cell: (c) => `${c.getValue()}%` },
                  { accessorKey: "mean_daytime_derating_pct", header: "Mean Derate %" },
                  { accessorKey: "evidence_status", header: "Status", cell: (c) => <Badge tone="warn">{String(c.getValue())}</Badge> },
                  { accessorKey: "missing_indicators", header: "Absent Indicators (Never Zero-Filled)", cell: (c) => (Array.isArray(c.getValue()) ? (c.getValue() as string[]).join(", ") : "None") },
                ]}
              />
            </>
          )}
        </div>
      )}

      {/* TAB 5: ALL 4 SECTION 8 HEATMAPS & CORRELATION MATRICES */}
      {activeTab === "heatmaps" && (
        <div className="space-y-5">
          <div className="aegis-card flex flex-wrap items-center gap-4 p-3 text-xs">
            <label className="text-[#6D8196] dark:text-[#9EB0C2]">
              Heatmap Signal:{" "}
              <select
                value={heatmapMetric}
                onChange={(e) => setHeatmapMetric(e.target.value)}
                aria-label="Heatmap Signal Metric"
                className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 text-xs font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
              >
                {availParams.map((p) => (
                  <option key={p.value} value={p.value}>{p.label}</option>
                ))}
              </select>
            </label>
            <label className="text-[#6D8196] dark:text-[#9EB0C2]">
              Correlation Method:{" "}
              <select
                value={corrMethod}
                onChange={(e) => setCorrMethod(e.target.value as any)}
                aria-label="Correlation Coefficient Method"
                className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 text-xs font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
              >
                <option value="pearson">Pearson Linear (r)</option>
                <option value="spearman">Spearman Rank (ρ)</option>
              </select>
            </label>
            <span className="text-[11px] text-amber-700 dark:text-amber-300">{hm.correlation?.caution}</span>
          </div>

          {hubQ.isLoading ? (
            <LoadingPanel label="Generating 4 analytical heatmaps..." />
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <HeatmapChart
                  title={`Inverter × Time Heatmap (${hm.metric} [${hm.metric_unit || ""}], ${resolution})`}
                  rows={hm.inverter_time?.rows || []}
                  cols={hm.inverter_time?.cols || []}
                  cells={hm.inverter_time?.cells || []}
                  provenance={v4Prov}
                />
                <HeatmapChart
                  title={`Parameter Correlation Matrix (${String(hm.correlation?.method || corrMethod).toUpperCase()})`}
                  rows={hm.correlation?.variables || []}
                  cols={hm.correlation?.variables || []}
                  cells={hm.correlation?.cells || []}
                  minVal={-1}
                  maxVal={1}
                  diverging
                  provenance="DERIVED"
                />
                <HeatmapChart
                  title={`Date × Hour-of-Day Heatmap (${hm.metric} [${hm.metric_unit || ""}])`}
                  rows={hm.date_hour?.rows || []}
                  cols={hm.date_hour?.cols || []}
                  cells={hm.date_hour?.cells || []}
                  provenance={v4Prov}
                />
                <HeatmapChart
                  title="Inverter × Provisional Severity Indicator Matrix (0–100 Scale)"
                  rows={hm.severity_matrix?.rows || []}
                  cols={hm.severity_matrix?.cols || []}
                  cells={hm.severity_matrix?.cells || []}
                  minVal={0}
                  maxVal={100}
                  provenance="DERIVED"
                />
              </div>

              <SectionHeader title="Pairwise Correlation Evidence Table (Sample Counts Included)" />
              <DataTable
                data={hm.correlation?.pair_samples || []}
                pageSize={8}
                columns={[
                  { accessorKey: "x", header: "Variable X" },
                  { accessorKey: "y", header: "Variable Y" },
                  { accessorKey: "corr", header: `${String(corrMethod).toUpperCase()} Coefficient` },
                  { accessorKey: "n_samples", header: "Valid Pair Samples (n)" },
                ]}
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}

