"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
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
import { evidenceTone, fmtNum } from "@/lib/utils";

type InvDetailTab = "perf_validation" | "electrical_stats" | "thermal_efficiency" | "heatmaps_anomalies";

export default function AssetDetailPage() {
  const params = useParams<{ assetId: string }>();
  const router = useRouter();
  const assetId = decodeURIComponent(params.assetId || "INV-1");
  const [detailTab, setDetailTab] = useState<InvDetailTab>("perf_validation");
  const [resolution, setResolution] = useState<"hourly" | "daily" | "weekly" | "monthly">("daily");
  const [selectedParam, setSelectedParam] = useState("ac_power_kw");
  const [corrMethod, setCorrMethod] = useState<"pearson" | "spearman">("pearson");

  const q = useQuery({
    queryKey: ["asset-detail", assetId],
    queryFn: () => apiFetch(`/api/v1/assets/${encodeURIComponent(assetId)}`),
  });

  const dsId = q.data?.asset?.dataset_id || "zenodo_17775544";
  const assetType = q.data?.asset?.asset_type || "PV_INVERTER";
  const isPv = assetType === "PV_INVERTER";

  const pQ = useQuery({
    queryKey: ["asset-params", dsId, assetId],
    queryFn: () => apiFetch(`/api/v1/analytics/parameters?dataset_id=${encodeURIComponent(dsId)}&asset_id=${encodeURIComponent(assetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv,
  });

  const ovQ = useQuery({
    queryKey: ["asset-ov", dsId, assetId],
    queryFn: () => apiFetch(`/api/v1/overview?dataset_id=${encodeURIComponent(dsId)}&asset_id=${encodeURIComponent(assetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv,
  });

  const derQ = useQuery({
    queryKey: ["asset-der", dsId, assetId],
    queryFn: () => apiFetch(`/api/v1/analytics/derating?dataset_id=${encodeURIComponent(dsId)}&asset_id=${encodeURIComponent(assetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv,
  });

  const fcQ = useQuery({
    queryKey: ["asset-fc", dsId, assetId],
    queryFn: () => apiFetch(`/api/v1/v4/derating-forecast-series?dataset_id=${encodeURIComponent(dsId)}&asset_category=PV_INVERTER&asset_id=${encodeURIComponent(assetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv,
  });

  const thQ = useQuery({
    queryKey: ["asset-th", dsId, assetId],
    queryFn: () => apiFetch(`/api/v1/analytics/thermal?dataset_id=${encodeURIComponent(dsId)}&asset_id=${encodeURIComponent(assetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv,
  });

  const effQ = useQuery({
    queryKey: ["asset-eff", dsId, assetId],
    queryFn: () => apiFetch(`/api/v1/analytics/efficiency?dataset_id=${encodeURIComponent(dsId)}&asset_id=${encodeURIComponent(assetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv,
  });

  const hubQ = useQuery({
    queryKey: ["asset-hub", dsId, assetId, resolution, selectedParam, corrMethod],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/analytics-hub?dataset_id=${encodeURIComponent(dsId)}&asset_id=${encodeURIComponent(assetId)}&resolution=${resolution}&parameter=${encodeURIComponent(selectedParam)}&corr_method=${corrMethod}`
      ),
    enabled: Boolean(q.data?.asset?.id) && isPv,
  });

  const simAssetId = assetId.replace(/^INV-(\d)$/, "INV-0$1");
  const simThQ = useQuery({
    queryKey: ["asset-sim-th", simAssetId],
    queryFn: () => apiFetch(`/api/v1/analytics/thermal?dataset_id=synthetic_pv_benchmark&asset_id=${encodeURIComponent(simAssetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv && dsId !== "synthetic_pv_benchmark",
  });
  const simEffQ = useQuery({
    queryKey: ["asset-sim-eff", simAssetId],
    queryFn: () => apiFetch(`/api/v1/analytics/efficiency?dataset_id=synthetic_pv_benchmark&asset_id=${encodeURIComponent(simAssetId)}`),
    enabled: Boolean(q.data?.asset?.id) && isPv && dsId !== "synthetic_pv_benchmark",
  });
  const simHubQ = useQuery({
    queryKey: ["asset-sim-hub", simAssetId, resolution],
    queryFn: () => apiFetch(`/api/v1/v4/analytics-hub?dataset_id=synthetic_pv_benchmark&asset_id=${encodeURIComponent(simAssetId)}&resolution=${resolution}`),
    enabled: Boolean(q.data?.asset?.id) && isPv && dsId !== "synthetic_pv_benchmark",
  });

  if (q.isLoading) return <LoadingPanel label={`Loading Asset Intelligence workspace for ${assetId}...`} />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const { asset, configuration, parameter_health, derating_summary, applicability, model_executions, investigations, reports } = q.data;
  const der = derating_summary || {};
  const ts: any[] = pQ.data?.timeseries || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));
  const isSynth = dsId === "synthetic_pv_benchmark";
  const v4Prov = isSynth ? "SIMULATED" : "MEASURED";

  const fc = fcQ.data || {};
  const hist: any[] = fc.historical || [];
  const fcast: any[] = fc.forecast || [];
  const nowTs: string | null = fc.now_timestamp || null;
  const allTimes = [...hist.map((r) => r.timestamp), ...fcast.map((r) => r.timestamp)];
  const padHist = Array(fcast.length).fill(null);
  const padFut = Array(hist.length).fill(null);
  const fcMeta = fc.prediction_metadata || {};

  const legacyCharts = ovQ.data?.charts || {};
  const engTs: any[] = legacyCharts.engineering_ts || [];
  const irrRel: any[] = legacyCharts.irradiance_temp_power || [];
  const derTimeline: any[] = legacyCharts.derating_events_timeline || [];
  const contribParams: any[] = legacyCharts.contributing_parameters || [];
  const pvoTrace: any[] = derQ.data?.prediction?.predicted_vs_observed_trace || [];
  const pvoBounds = pvoTrace.flatMap((r) => [r.observed_derating_pct, r.predicted_derating_pct]).filter((v) => v != null) as number[];
  const pvoMin = pvoBounds.length ? Math.floor(Math.min(...pvoBounds)) : 0;
  const pvoMax = pvoBounds.length ? Math.ceil(Math.max(...pvoBounds)) : 50;

  const hub = hubQ.data || {};
  const availParams: any[] = hub.available_parameters || [{ value: "ac_power_kw", label: "AC Active Power (kW)" }];
  const elec = hub.electrical || {};
  const statSeries = hub.statistical_parameter_series || {};
  const ranks = hub.rankings || {};
  const hm = hub.heatmaps || {};
  const anom = hub.persistent_anomalies || {};
  const exTherm = hub.thermal || {};

  const thData = thQ.data || {};
  const thSupported = Boolean(thData.junction_temp_supported);
  const simThData = simThQ.data || {};
  const thSer: any[] = thSupported ? thData.thermal_impact?.series || [] : simThData.thermal_impact?.series || [];
  const rainCycles: any[] = thSupported ? thData.rainflow?.cycles || [] : simThData.rainflow?.cycles || [];
  const isThSimFallback = !thSupported && thSer.length > 0;
  const activeThermHub = exTherm.thermal_supported ? exTherm : simHubQ.data?.thermal || {};
  const effData = effQ.data?.efficiency || {};
  const simEffData = simEffQ.data?.efficiency || {};
  const effTs: any[] = effData.supported ? effData.timeseries || [] : simEffData.timeseries || [];
  const isEffSimFallback = !effData.supported && effTs.length > 0;
  const simElec = simHubQ.data?.electrical || {};

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Asset Intelligence · ${asset.id}`}
        subtitle={`${asset.name} (${asset.asset_type}) · Derating Status: ${der.operating_status || "Pending"} · Expected Ref: ${der.expected_power_model || "Unavailable"}`}
        right={
          <div className="flex flex-wrap gap-2">
            <Link href="/derating" className="rounded border border-[#6D8196]/45 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-[#82C8E5]">
              Derating Workspace
            </Link>
            <button
              type="button"
              onClick={() => router.push(`/investigations?asset=${encodeURIComponent(asset.id)}&dataset=${encodeURIComponent(dsId)}`)}
              className="rounded bg-[#0047AB] text-white px-3 py-1.5 text-xs font-bold  hover:bg-[#00398A]"
            >
              Launch Investigation on {asset.id}
            </button>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <KpiCard label="Operating Condition" value={der.operating_status || "Pending"} foot={`${der.event_count ?? 0} derating episodes`} tone={der.operating_status === "Normal" ? "ok" : "warn"} />
        <KpiCard label="Rack Area" value={configuration?.rack_area_m2 ? `${fmtNum(configuration.rack_area_m2, 1)} m²` : "Unconfigured"} foot="Array aperture" />
        <KpiCard label="Rated Power" value={configuration?.rated_power_kw ? `${configuration.rated_power_kw} kW` : "Unconfigured"} foot="Nameplate rating" />
        <KpiCard label="R_th (j-c)" value={configuration?.rth_jc_c_per_kw ? `${configuration.rth_jc_c_per_kw} °C/kW` : "0.25 °C/kW (SIM)"} foot={configuration?.rth_jc_c_per_kw ? "Thermal datasheet param" : "SIMULATED PREVIEW (Ribeiro 2024)"} tone={configuration?.rth_jc_c_per_kw ? "ok" : "warn"} />
        <KpiCard label="Investigations" value={(investigations || []).length} foot={`${(reports || []).length} exported reports`} />
      </div>

      {/* Section 1 — Inverter Operating Parameters */}
      <SectionHeader
        title="Section 1 — Inverter Operating Parameters & Provenance Classification"
        subtitle="Strict honesty: unavailable signals display NOT AVAILABLE — REQUIRED INPUT NOT PRESENT; estimates and synthetic proxies are explicitly tagged"
        right={<Link href="/parameters" className="text-xs text-[#82C8E5] underline">Full Multi-Axis Monitor →</Link>}
      />
      <DataTable
        data={parameter_health?.parameters || []}
        pageSize={16}
        exportName={`aegis_parameters_${asset.id}`}
        columns={[
          { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold text-slate-100">{String(c.getValue())}</span> },
          { accessorKey: "latest_value", header: "Latest", cell: (c) => (c.getValue() == null ? "—" : fmtNum(c.getValue() as number, 3)) },
          { accessorKey: "unit", header: "Unit" },
          { accessorKey: "timestamp", header: "Timestamp", cell: (c) => <span className="font-mono text-[11px]">{c.getValue() ? String(c.getValue()).slice(0, 16) : "—"}</span> },
          {
            accessorKey: "measurement_classification",
            header: "Classification",
            cell: (c) => {
              const s = String(c.getValue());
              return <Badge tone={s.includes("NOT AVAILABLE") ? "crit" : s.includes("SYNTHETIC") ? "warn" : "ok"}>{s}</Badge>;
            },
          },
          { accessorKey: "operating_range", header: "Operating Range" },
          { accessorKey: "trend", header: "Trend" },
          { accessorKey: "alert_status", header: "Alert" },
          { accessorKey: "model_dependencies", header: "Model Dependencies" },
        ]}
      />

      {/* Section 2 — Parameter Monitoring Graphs */}
      {ts.length > 0 && (
        <>
          <SectionHeader title="Section 2 — Parameter Monitoring Time-Series" />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <EChart
              title="Actual vs Expected AC Power & Irradiance"
              provenance={dsId}
              height={290}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: timestamps },
                yAxis: [{ type: "value", name: "kW" }, { type: "value", name: "W/m²" }],
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "Actual AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: ts.map((r) => r.ac_power_kw) },
                  { name: "Expected AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: ts.map((r) => r.expected_ac_kw) },
                  { name: "Irradiance (W/m²)", type: "line", yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#82C8E5" }, lineStyle: { color: "#82C8E5", opacity: 0.75 }, data: ts.map((r) => r.irradiance_wm2) },
                ],
              }}
            />
            <EChart
              title="Derating Percentage (%) & Ambient / Thermal Trajectory"
              subtitle="Preserved asset-scoped derating trajectory paired with ambient & optional Tj telemetry"
              footerNote="High derating coinciding with flat ambient temperature indicates electrical/irradiance curtailment rather than thermal stress."
              provenance={v4Prov}
              height={290}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: timestamps, name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                yAxis: [{ type: "value", name: "Derate %" }, { type: "value", name: "°C" }],
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "Derating (%)", type: "line" as const, showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 2 }, data: ts.map((r) => r.derating_pct) },
                  ...(ts.some((r) => r.junction_temp_c != null) ? [{ name: "IGBT Tj (°C)", type: "line" as const, yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C" }, data: ts.map((r) => r.junction_temp_c) }] : []),
                  { name: "Ambient (°C)", type: "line" as const, yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#82C8E5" }, lineStyle: { color: "#82C8E5" }, data: ts.map((r) => r.ambient_temp_c) },
                ],
              }}
            />
          </div>
        </>
      )}

      {/* INDIVIDUAL INVERTER DETAILED ENGINEERING ANALYSIS SUITE (ALL CHARTS SCOPED TO THIS ASSET) */}
      {!isPv ? (
        <AlertBanner
          tone="info"
          title={`Non-Inverter Asset Workspace (${assetType})`}
          message={`Asset ${asset.id} belongs to ${assetType}. Use the dedicated module workspace below for ${assetType}-specific physics and telemetry.`}
        />
      ) : (
        <div className="space-y-4">
          <SectionHeader
            title={`Individual Detailed Analysis Charts · ${asset.id}`}
            subtitle={`Strictly isolated to ${asset.id} (${dsId}) — zero peer mixing`}
            right={
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <label className="text-[#6D8196] dark:text-[#9EB0C2]">
                  Resolution:
                  <select
                    value={resolution}
                    onChange={(e) => setResolution(e.target.value as any)}
                    aria-label="Individual Asset Resolution"
                    className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
                  >
                    <option value="hourly">Hourly</option>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="monthly">Monthly</option>
                  </select>
                </label>
                <label className="text-[#6D8196] dark:text-[#9EB0C2]">
                  Parameter:
                  <select
                    value={selectedParam}
                    onChange={(e) => setSelectedParam(e.target.value)}
                    aria-label="Individual Asset Parameter"
                    className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
                  >
                    {availParams.map((p) => (
                      <option key={p.value} value={p.value}>{p.label}</option>
                    ))}
                  </select>
                </label>
                <label className="text-[#6D8196] dark:text-[#9EB0C2]">
                  Corr:
                  <select
                    value={corrMethod}
                    onChange={(e) => setCorrMethod(e.target.value as any)}
                    aria-label="Individual Asset Correlation"
                    className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
                  >
                    <option value="pearson">Pearson</option>
                    <option value="spearman">Spearman</option>
                  </select>
                </label>
              </div>
            }
          />

          <div className="aegis-card flex flex-wrap gap-1.5 p-2.5 text-xs" role="tablist">
            {[
              { id: "perf_validation", label: "Derating, Forecast & Holdout Validation" },
              { id: "electrical_stats", label: "Electrical & Multi-Resolution IQR/MAD" },
              { id: "thermal_efficiency", label: "Thermal, Rainflow & Conversion Efficiency" },
              { id: "heatmaps_anomalies", label: "Heatmaps & 8-Class Anomalies" },
            ].map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={detailTab === t.id}
                onClick={() => setDetailTab(t.id as InvDetailTab)}
                className={
                  detailTab === t.id
                    ? "rounded bg-[#0047AB] px-3 py-1.5 font-semibold text-white"
                    : "rounded border border-[#6D8196]/40 px-3 py-1.5 font-medium text-slate-700 hover:border-[#0047AB] dark:text-[#CBD5E1]"
                }
              >
                {t.label}
              </button>
            ))}
          </div>

          {detailTab === "perf_validation" && (
            derQ.isLoading || ovQ.isLoading || fcQ.isLoading ? (
              <LoadingPanel label={`Computing derating validation, loss & irradiance profiles for ${asset.id}...`} />
            ) : (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                {hist.length > 0 && (
                  <EChart
                    title={`${asset.id} · Measured vs Expected AC & Forward Forecast (> NOW)`}
                    subtitle={`Chronological boundary at NOW · MAE=${fmtNum(fcMeta.validation_metrics?.mae_pct, 2)}% · R²=${fmtNum(fcMeta.validation_metrics?.r2, 3)}`}
                    footerNote="Strictly separates historical SCADA telemetry (<= NOW) from model-predicted forward power (> NOW)."
                    provenance={`${v4Prov} + PREDICTED`}
                    height={300}
                    option={{
                      legend: { top: 2, type: "scroll" },
                      xAxis: { type: "category", data: allTimes, name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "value", name: "Power (kW)" },
                      dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                      series: [
                        {
                          name: "Measured AC (kW)",
                          type: "line",
                          showSymbol: false,
                          itemStyle: { color: "#0047AB" },
                          data: [...hist.map((r) => r.measured_ac_kw), ...padHist],
                          markLine: nowTs ? { silent: true, label: { formatter: "NOW", color: "#B91C1C" }, lineStyle: { color: "#B91C1C", type: "dashed", width: 2 }, data: [{ xAxis: nowTs }] } : undefined,
                        },
                        { name: "Expected AC (DERIVED)", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, data: [...hist.map((r) => r.expected_ac_kw), ...padHist] },
                        { name: "Predicted AC > NOW", type: "line", showSymbol: true, symbolSize: 5, itemStyle: { color: "#4F46E5" }, lineStyle: { color: "#4F46E5", type: "dashed", width: 2 }, data: [...padFut, ...fcast.map((r) => r.predicted_ac_kw)] },
                      ],
                    }}
                  />
                )}

                {pvoTrace.length > 0 && (
                  <EChart
                    title={`${asset.id} · Observed vs Predicted Derating (Holdout Validation)`}
                    subtitle={`Out-of-sample test trace (n=${pvoTrace.length}) with 90% conformal uncertainty`}
                    footerNote="Validates predictive fidelity directly on held-out timestamps for this specific inverter."
                    provenance="PREDICTED"
                    height={300}
                    option={{
                      legend: { top: 2, type: "scroll" },
                      xAxis: { type: "category", data: pvoTrace.map((r) => String(r.timestamp).slice(0, 16)), name: "Holdout UTC", nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "value", name: "Derating (%)" },
                      dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                      series: [
                        { name: "Observed Derating (%)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, data: pvoTrace.map((r) => r.observed_derating_pct) },
                        { name: "Predicted Derating (%)", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: pvoTrace.map((r) => r.predicted_derating_pct) },
                        { name: "90% PI Upper", type: "line", showSymbol: false, lineStyle: { color: "#6D8196", type: "dotted", opacity: 0.45 }, data: pvoTrace.map((r) => r.ci_high) },
                        { name: "90% PI Lower", type: "line", showSymbol: false, lineStyle: { color: "#6D8196", type: "dotted", opacity: 0.45 }, data: pvoTrace.map((r) => r.ci_low) },
                      ],
                    }}
                  />
                )}

                {pvoTrace.length > 0 && (
                  <EChart
                    title={`${asset.id} · Observed vs Predicted Derating Parity Scatter (y = x)`}
                    subtitle={`Holdout MAE=${fmtNum(fcMeta.validation_metrics?.mae_pct, 2)}% · R²=${fmtNum(fcMeta.validation_metrics?.r2, 3)}`}
                    footerNote="Alignment along the dashed crimson y=x line indicates unbiased predictions."
                    provenance="PREDICTED"
                    height={295}
                    option={{
                      tooltip: { trigger: "item" },
                      legend: { top: 2 },
                      grid: { left: 56, right: 22, top: 44, bottom: 48, containLabel: true },
                      xAxis: { type: "value", name: "Observed Derating (%)", nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "value", name: "Predicted Derating (%)" },
                      series: [
                        { name: "Holdout Pairs", type: "scatter", symbolSize: 6, itemStyle: { color: "#0047AB", opacity: 0.7 }, data: pvoTrace.filter((r) => r.observed_derating_pct != null && r.predicted_derating_pct != null).map((r) => [r.observed_derating_pct, r.predicted_derating_pct]) },
                        { name: "y = x Parity", type: "line", showSymbol: false, lineStyle: { color: "#B91C1C", type: "dashed" }, data: [[pvoMin, pvoMin], [pvoMax, pvoMax]] },
                      ],
                    }}
                  />
                )}

                <EChart
                  title={`${asset.id} · Estimated Power Loss Over Time (kW)`}
                  subtitle="Loss (kW) = max(0, Expected AC - Measured AC) across comparable daytime intervals"
                  footerNote="Captures cumulative energy deficit before investigating root cause."
                  provenance={isSynth ? "SIMULATED" : "DERIVED"}
                  height={295}
                  option={{
                    xAxis: { type: "category", data: engTs.map((r) => String(r.timestamp).slice(0, 16)), name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                    yAxis: { type: "value", name: "Power Loss (kW)" },
                    dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                    series: [{ name: "Power Loss (kW)", type: "line", showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C", width: 2 }, areaStyle: { opacity: 0.15, color: "#B91C1C" }, data: engTs.map((r) => r.power_loss_kw) }],
                  }}
                />

                <EChart
                  title={`${asset.id} · Irradiance, Ambient Temp & AC Power Coupling`}
                  subtitle={`Color scale maps Ambient Temp (°C) across ${irrRel.length} intervals`}
                  footerNote="Separates expected solar-irradiance curve from high-ambient or curtailed outliers."
                  provenance={v4Prov}
                  height={300}
                  option={{
                    tooltip: { trigger: "item" },
                    legend: { top: 2 },
                    grid: { left: 56, right: 64, top: 44, bottom: 48, containLabel: true },
                    xAxis: { type: "value", name: "Irradiance (W/m²)", nameLocation: "middle", nameGap: 26 },
                    yAxis: { type: "value", name: "AC Power (kW)" },
                    visualMap: { min: 5, max: 45, dimension: 2, orient: "vertical", right: 4, top: "middle", text: ["45°C", "5°C"], inRange: { color: ["#0047AB", "#82C8E5", "#D97706", "#B91C1C"] } },
                    series: [
                      { name: "Observed [Irr, AC, Ta°C]", type: "scatter", symbolSize: 5, data: irrRel.map((r) => [r.irradiance_wm2, r.ac_power_kw, r.ambient_temp_c ?? 25]) },
                      { name: "Expected Baseline (kW)", type: "scatter", symbolSize: 4, itemStyle: { color: "#0F766E", opacity: 0.65 }, data: irrRel.map((r) => [r.irradiance_wm2, r.expected_ac_kw]) },
                    ],
                  }}
                />

                <EChart
                  title={`${asset.id} · Derating Episodes & Top Parameter Associations`}
                  subtitle={`${derTimeline.length} sustained episodes recorded on ${asset.id}`}
                  footerNote="Amber bars track peak episode derating (%); crimson line overlays lost energy (kWh)."
                  provenance="DERIVED"
                  height={300}
                  option={{
                    legend: { top: 2 },
                    xAxis: { type: "category", data: derTimeline.map((e) => String(e.start).slice(5, 16)), name: "Episode Start", nameLocation: "middle", nameGap: 26 },
                    yAxis: [{ type: "value", name: "Peak Derate (%)" }, { type: "value", name: "Energy Loss (kWh)" }],
                    series: [
                      { name: "Peak Derating (%)", type: "bar", itemStyle: { color: "#D97706" }, data: derTimeline.map((e) => e.peak_derating_pct) },
                      { name: "Energy Loss (kWh)", type: "line", yAxisIndex: 1, itemStyle: { color: "#B91C1C" }, data: derTimeline.map((e) => e.energy_loss_kwh) },
                    ],
                  }}
                />

                {contribParams.length > 0 && (
                  <div className="xl:col-span-2">
                    <EChart
                      title={`${asset.id} · Top Contributing Parameters (|Correlation| Magnitude)`}
                      subtitle="Ranked by association with next-step derating on this inverter"
                      footerNote="Association strength does not prove causality when internal sensors are absent."
                      provenance="DERIVED"
                      height={260}
                      option={{
                        xAxis: { type: "value", name: "|Correlation|", nameLocation: "middle", nameGap: 26 },
                        yAxis: { type: "category", data: [...contribParams].reverse().map((p) => p.display_name), axisLabel: { fontSize: 10 } },
                        series: [{ name: "|r|", type: "bar", itemStyle: { color: "#0047AB" }, data: [...contribParams].reverse().map((p) => p.abs_importance) }],
                      }}
                    />
                  </div>
                )}
              </div>
            )
          )}

          {detailTab === "electrical_stats" && (
            hubQ.isLoading ? (
              <LoadingPanel label={`Computing ${resolution} statistics, IQR/MAD & electrical curves for ${asset.id}...`} />
            ) : (
              <div className="space-y-4">
                <StatMetaStrip statData={statSeries} />
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                  <StatisticalBandChart statData={statSeries} provenance={v4Prov} />
                  <BoxplotChart statData={statSeries} provenance={v4Prov} />
                  <StatisticalBandChart
                    title={`${asset.id} · Apparent Power S = sqrt(P² + Q²)`}
                    statData={elec.apparent_power?.supported ? elec.apparent_power : simElec.apparent_power}
                    provenance={elec.apparent_power?.supported ? v4Prov : "SIMULATED PREVIEW (synthetic_pv_benchmark)"}
                  />
                  <StatisticalBandChart
                    title={`${asset.id} · Power Factor PF = P / S`}
                    statData={elec.power_factor?.supported ? elec.power_factor : simElec.power_factor}
                    provenance={elec.power_factor?.supported ? v4Prov : "SIMULATED PREVIEW (synthetic_pv_benchmark)"}
                  />
                  <ScatterRegressionChart title={`${asset.id} · Active Power vs Irradiance`} scatter={elec.scatters?.ac_vs_irradiance} provenance={v4Prov} />
                  <ScatterRegressionChart title={`${asset.id} · Active Power vs Ambient Temp`} scatter={elec.scatters?.ac_vs_ambient} provenance={v4Prov} />
                </div>

                {Object.entries(ranks.trend_slopes_by_unit || {}).length > 0 && (
                  <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                    {Object.entries(ranks.trend_slopes_by_unit || {}).map(([unitKey, rows]: [string, any]) => (
                      <EChart
                        key={unitKey}
                        title={`${asset.id} · Elapsed-Time OLS Slopes [${unitKey}]`}
                        subtitle={`Exact elapsed-time slope grouped strictly by unit (${unitKey})`}
                        footerNote="Window slope is descriptive only and must not be read directly as ageing."
                        provenance="DERIVED"
                        height={250}
                        option={{
                          xAxis: { type: "value", name: unitKey, nameLocation: "middle", nameGap: 26 },
                          yAxis: { type: "category", data: [...rows].reverse().map((r: any) => r.display_name), axisLabel: { fontSize: 10 } },
                          series: [{ name: unitKey, type: "bar", data: [...rows].reverse().map((r: any) => ({ value: r.slope, itemStyle: { color: r.slope < 0 ? "#B91C1C" : "#0F766E" } })) }],
                        }}
                      />
                    ))}
                  </div>
                )}

                <SlopeEfficiencyAndDriverGrid ranks={ranks} simRanks={simHubQ.data?.rankings} titlePrefix={asset.id} />

                <DataTable
                  data={hub.summary_statistics_table || []}
                  pageSize={10}
                  exportName={`aegis_${asset.id}_summary_stats`}
                  columns={[
                    { accessorKey: "display_name", header: "Parameter" },
                    { accessorKey: "unit", header: "Unit" },
                    { accessorKey: "valid_count", header: "Valid n" },
                    { accessorKey: "missing_count", header: "Missing n" },
                    { accessorKey: "mean", header: "Mean" },
                    { accessorKey: "median", header: "Median" },
                    { accessorKey: "q1", header: "Q1" },
                    { accessorKey: "q3", header: "Q3" },
                    { accessorKey: "iqr", header: "IQR" },
                    { accessorKey: "mad", header: "MAD" },
                  ]}
                />
              </div>
            )
          )}

          {detailTab === "thermal_efficiency" && (
            <div className="space-y-4">
              {!thSupported && (
                <>
                  <AlertBanner
                    tone="warn"
                    title={`${asset.id} Measured Thermal & Efficiency Withheld — Showing SIMULATED PREVIEW (${simAssetId})`}
                    message="IGBT junction/heatsink temperatures and DC input power are absent in zenodo_17775544. Measured meteorological Ambient Temperature statistics and clearly labeled SIMULATED PREVIEW curves from synthetic_pv_benchmark are displayed below."
                  />
                  {exTherm.series_stats?.ambient_temp_c?.supported && (
                    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                      <StatisticalBandChart title={`${asset.id} · Measured Ambient Boundary (${resolution})`} statData={exTherm.series_stats.ambient_temp_c} provenance="MEASURED" />
                      <BoxplotChart title={`${asset.id} · Ambient Boundary Box Plot`} statData={exTherm.series_stats.ambient_temp_c} provenance="MEASURED" />
                    </div>
                  )}
                </>
              )}

              {thSer.length > 0 && (
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                  <EChart
                    title={`${asset.id} · IGBT Junction, Heatsink & Ambient (°C)`}
                    subtitle={isThSimFallback ? `SIMULATED PREVIEW from synthetic_pv_benchmark (${simAssetId})` : "SIMULATED thermal ODE trace"}
                    footerNote="Strict Provenance: Synthetic proxy ODE curves evaluate thermal pipeline without fabricating measured IGBT SCADA."
                    provenance={isThSimFallback ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : "SIMULATED"}
                    height={300}
                    option={{
                      legend: { top: 2 },
                      xAxis: { type: "category", data: thSer.map((r) => String(r.timestamp || "").slice(0, 16)) },
                      yAxis: { type: "value", name: "°C" },
                      dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                      series: [
                        { name: "Tj (°C)", type: "line", showSymbol: false, lineStyle: { color: "#B91C1C" }, data: thSer.map((r) => r.junction_temp_c) },
                        { name: "Th (°C)", type: "line", showSymbol: false, lineStyle: { color: "#D97706" }, data: thSer.map((r) => r.heatsink_temp_c) },
                        { name: "Ta (°C)", type: "line", showSymbol: false, lineStyle: { color: "#0047AB" }, data: thSer.map((r) => r.ambient_temp_c) },
                      ],
                    }}
                  />
                  <EChart
                    title={`${asset.id} · Thermal Swing Distribution (ASTM E1049-85 Rainflow Cycles)`}
                    subtitle={`Extracted ${rainCycles.length} closed thermal hysteresis swings · Showing first ${Math.min(60, rainCycles.length)} cycles`}
                    footerNote="Cycle swings ΔTj (K) colored by stress intensity (<5 K mild, 5–15 K moderate, >=15 K severe)."
                    provenance={isThSimFallback ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : "SIMULATED"}
                    height={310}
                    option={{
                      tooltip: {
                        trigger: "axis",
                        axisPointer: { type: "shadow" },
                        formatter: (params: any) => {
                          const p = Array.isArray(params) ? params[0] : params;
                          const cyc = rainCycles[p.dataIndex];
                          if (!cyc) return "";
                          const rng = Number(cyc.range_c ?? cyc.range_delta_t ?? 0);
                          return `Cycle C${p.dataIndex + 1}<br/>Swing ΔTj: <b>${fmtNum(rng, 2)} K</b><br/>Amplitude: <b>${fmtNum(cyc.amplitude_c, 2)} K</b><br/>Mean: <b>${fmtNum(cyc.mean_c, 2)} °C</b><br/>Weight: <b>${cyc.count ?? 1.0}</b>`;
                        },
                      },
                      xAxis: { type: "category", data: rainCycles.slice(0, 60).map((_, i) => `C${i + 1}`), name: "Cycle Index", nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "value", name: "ΔTj (K)" },
                      dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                      series: [
                        {
                          name: "ΔTj (K)",
                          type: "bar",
                          data: rainCycles.slice(0, 60).map((r) => {
                            const val = Number(r.range_c ?? r.range_delta_t ?? 0);
                            return {
                              value: val,
                              itemStyle: { color: val >= 15 ? "#B91C1C" : val >= 5 ? "#D97706" : "#0047AB" },
                            };
                          }),
                        },
                      ],
                    }}
                  />
                  <ScatterRegressionChart
                    title={`${asset.id} · AC Power vs IGBT Tj`}
                    scatter={activeThermHub.scatters?.ac_vs_tj}
                    provenance={isThSimFallback ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : "SIMULATED"}
                  />
                  <ScatterRegressionChart
                    title={`${asset.id} · AC Power vs ΔT_IGBT`}
                    scatter={activeThermHub.scatters?.ac_vs_delta_t_igbt}
                    provenance={isThSimFallback ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : "SIMULATED"}
                  />
                </div>
              )}

              {effTs.length > 0 && (
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                  <EChart
                    title={`${asset.id} · Conversion Efficiency η = (P_AC / P_DC) × 100`}
                    subtitle={isEffSimFallback ? `SIMULATED PREVIEW (${simAssetId}) — measured dc_power_kw absent` : "Computed strictly where P_DC > 1.0 kW"}
                    provenance={isEffSimFallback ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : isSynth ? "SIMULATED" : "DERIVED"}
                    height={290}
                    option={{
                      legend: { top: 2 },
                      xAxis: { type: "category", data: effTs.map((r) => String(r.timestamp).slice(0, 16)) },
                      yAxis: { type: "value", name: "Efficiency (%)", min: 82, max: 100 },
                      dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                      series: [
                        { name: "Efficiency (%)", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, data: effTs.map((r) => r.efficiency_pct) },
                        { name: "Baseline (%)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { type: "dashed" }, data: effTs.map((r) => r.reference_efficiency_pct) },
                      ],
                    }}
                  />
                  <EChart
                    title={`${asset.id} · Total Conversion Losses (P_DC - P_AC kW)`}
                    subtitle={isEffSimFallback ? `SIMULATED PREVIEW (${simAssetId}) — direct boundary loss` : "Direct electrical dissipation across inverter stage"}
                    provenance={isEffSimFallback ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : isSynth ? "SIMULATED" : "DERIVED"}
                    height={290}
                    option={{
                      xAxis: { type: "category", data: effTs.map((r) => String(r.timestamp).slice(0, 16)) },
                      yAxis: { type: "value", name: "Losses (kW)" },
                      dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                      series: [{ name: "Losses (kW)", type: "line", showSymbol: false, itemStyle: { color: "#B91C1C" }, data: effTs.map((r) => r.losses_kw) }],
                    }}
                  />
                </div>
              )}
            </div>
          )}

          {detailTab === "heatmaps_anomalies" && (
            hubQ.isLoading ? (
              <LoadingPanel label={`Computing ${asset.id} Date×Hour heatmap, correlations & 8-class anomaly taxonomy...`} />
            ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <HeatmapChart
                  title={`${asset.id} · Date × Hour-of-Day Operating Heatmap (${hm.metric || "ac_power_kw"})`}
                  rows={hm.date_hour?.rows || []}
                  cols={hm.date_hour?.cols || []}
                  cells={hm.date_hour?.cells || []}
                  provenance={v4Prov}
                />
                <HeatmapChart
                  title={`${asset.id} · Parameter Correlation Matrix (${corrMethod.toUpperCase()})`}
                  rows={hm.correlation?.variables || []}
                  cols={hm.correlation?.variables || []}
                  cells={hm.correlation?.cells || []}
                  minVal={-1}
                  maxVal={1}
                  diverging
                  provenance="DERIVED"
                />
              </div>

              {Object.keys(anom.taxonomy_counts || {}).length > 0 && (
                <EChart
                  title={`${asset.id} · 8-Class Persistent Change & Anomaly Frequency`}
                  subtitle={anom.provenance_note}
                  footerNote="Detects transient outliers, EWMA drift, CUSUM steps, degradation patterns & DQ flatlines on this inverter."
                  provenance={anom.synthetic_flag ? "SIMULATED" : "DERIVED"}
                  height={270}
                  option={{
                    xAxis: { type: "value", name: "Events", nameLocation: "middle", nameGap: 26 },
                    yAxis: { type: "category", data: Object.keys(anom.taxonomy_counts || {}).reverse(), axisLabel: { fontSize: 10 } },
                    series: [
                      {
                        name: "Count",
                        type: "bar",
                        data: Object.entries(anom.taxonomy_counts || {}).reverse().map(([k, v]: any, i) => ({
                          value: v,
                          itemStyle: { color: k.includes("PERSISTENT") || k.includes("DEGRADATION") ? "#B91C1C" : AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length] },
                        })),
                      },
                    ],
                  }}
                />
              )}

              <DataTable
                data={anom.events || []}
                pageSize={8}
                exportName={`aegis_${asset.id}_8class_anomalies`}
                columns={[
                  { accessorKey: "event_class", header: "Class", cell: (c) => <Badge tone={String(c.getValue()).includes("PERSISTENT") || String(c.getValue()).includes("DEGRADATION") ? "crit" : "warn"}>{String(c.getValue())}</Badge> },
                  { accessorKey: "parameter", header: "Signal" },
                  { accessorKey: "start_time", header: "Start", cell: (c) => String(c.getValue()).slice(0, 16) },
                  { accessorKey: "duration_minutes", header: "Dur (min)" },
                  { accessorKey: "baseline", header: "Baseline" },
                  { accessorKey: "deviation_magnitude", header: "Max Dev" },
                  { accessorKey: "persistence_status", header: "Persistence" },
                  { accessorKey: "requires_investigation", header: "Investigate?", cell: (c) => (c.getValue() ? "YES" : "Monitor") },
                ]}
              />
            </div>
            )
          )}
        </div>
      )}

      <SectionHeader title="AEGMO Model Family Applicability" />
      <DataTable
        data={applicability || []}
        pageSize={10}
        columns={[
          { accessorKey: "display_name", header: "Model Family" },
          { accessorKey: "category", header: "Domain" },
          { accessorKey: "applicability_status", header: "Status", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "reason", header: "Reason / Evidence Gap" },
        ]}
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div>
          <SectionHeader title="Investigation History" />
          <DataTable
            data={investigations || []}
            pageSize={6}
            columns={[
              { accessorKey: "id", header: "ID", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
              { accessorKey: "evidence_status", header: "Evidence", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
              { accessorKey: "status", header: "Status" },
            ]}
            onRowClick={(r) => router.push(`/investigations?id=${encodeURIComponent(r.id)}`)}
          />
        </div>
        <div>
          <SectionHeader title="Recent Model Executions" />
          <DataTable
            data={model_executions || []}
            pageSize={6}
            columns={[
              { accessorKey: "model_id", header: "Model ID" },
              { accessorKey: "applicable", header: "Executed", cell: (c) => (c.getValue() ? <Badge tone="ok">YES</Badge> : <Badge tone="crit">BLOCKED</Badge>) },
              { accessorKey: "runtime_ms", header: "Runtime (ms)" },
            ]}
          />
        </div>
      </div>
    </div>
  );
}
