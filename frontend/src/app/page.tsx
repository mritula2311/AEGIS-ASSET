"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { fmtNum } from "@/lib/utils";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { SlopeEfficiencyAndDriverGrid } from "@/components/charts/SlopeAndDriverCharts";
import {
  BoxplotChart,
  HeatmapChart,
  StatisticalBandChart,
  StatMetaStrip,
} from "@/components/charts/AnalyticsHelpers";
import {
  AlertBanner,
  Badge,
  ErrorPanel,
  LoadingPanel,
  ProvenanceBadge,
  ProvenanceKpiCard,
  SectionHeader,
} from "@/components/ui/primitives";
import { Sliders } from "lucide-react";

type OverviewExtTab = "fleet_rankings" | "stats_iqr" | "heatmaps" | "anomalies_residuals";

export default function ExecutiveOverviewPage() {
  const {
    datasetId,
    assetCategory,
    assetId,
    siteFilter,
    provenanceFilter,
    dateStart,
    dateEnd,
    openImpactingDrawer,
  } = useAegisGlobal();
  const [ovExtTab, setOvExtTab] = useState<OverviewExtTab>("fleet_rankings");
  const [resolution, setResolution] = useState<"hourly" | "daily" | "weekly" | "monthly">("daily");
  const [corrMethod, setCorrMethod] = useState<"pearson" | "spearman">("pearson");

  const v4Qs = new URLSearchParams({
    dataset_id: datasetId,
    asset_category: assetCategory,
    provenance_filter: provenanceFilter,
  });
  if (assetId && assetId !== "All Assets") v4Qs.set("asset_id", assetId);
  if (siteFilter && siteFilter !== "ALL") v4Qs.set("site", siteFilter);
  if (dateStart) v4Qs.set("date_start", dateStart);
  if (dateEnd) v4Qs.set("date_end", dateEnd);

  const v4Q = useQuery({
    queryKey: ["v4-overview", datasetId, assetCategory, assetId, siteFilter, provenanceFilter, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/v4/asset-health-overview?${v4Qs.toString()}`),
  });

  const dateQs = `${dateStart ? `&date_start=${encodeURIComponent(dateStart)}` : ""}${dateEnd ? `&date_end=${encodeURIComponent(dateEnd)}` : ""}`;

  const pvFcQ = useQuery({
    queryKey: ["v4-fc-home", datasetId, assetCategory, assetId, dateStart, dateEnd],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/derating-forecast-series?dataset_id=${encodeURIComponent(datasetId)}&asset_category=${encodeURIComponent(assetCategory)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}${dateQs}`
      ),
  });

  const pvLegacyQ = useQuery({
    queryKey: ["overview-legacy", datasetId, assetId, dateStart, dateEnd],
    queryFn: () =>
      apiFetch(
        `/api/v1/overview?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}${dateQs}`
      ),
    enabled: assetCategory === "ALL" || assetCategory === "PV_INVERTER",
  });

  const hubQ = useQuery({
    queryKey: ["ov-hub", datasetId, assetId, dateStart, dateEnd, resolution, corrMethod],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/analytics-hub?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}${dateQs}&resolution=${resolution}&corr_method=${corrMethod}`
      ),
    enabled: assetCategory === "ALL" || assetCategory === "PV_INVERTER",
  });

  const perfQ = useQuery({
    queryKey: ["ov-perf", datasetId, assetId, dateStart, dateEnd],
    queryFn: () =>
      apiFetch(
        `/api/v1/analytics/performance?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}${dateQs}`
      ),
    enabled: assetCategory === "ALL" || assetCategory === "PV_INVERTER",
  });

  const behQ = useQuery({
    queryKey: ["ov-beh", datasetId],
    queryFn: () => apiFetch(`/api/v1/multi-asset/behaviour-discovery?dataset_id=${encodeURIComponent(datasetId)}`),
    enabled: assetCategory === "ALL" || assetCategory === "PV_INVERTER",
  });

  const simEffQ = useQuery({
    queryKey: ["ov-sim-eff-preview"],
    queryFn: () => apiFetch("/api/v1/analytics/efficiency?dataset_id=synthetic_pv_benchmark"),
    enabled: (assetCategory === "ALL" || assetCategory === "PV_INVERTER") && datasetId !== "synthetic_pv_benchmark",
  });

  const simThQ = useQuery({
    queryKey: ["ov-sim-th-preview"],
    queryFn: () => apiFetch("/api/v1/analytics/thermal?dataset_id=synthetic_pv_benchmark"),
    enabled: (assetCategory === "ALL" || assetCategory === "PV_INVERTER") && datasetId !== "synthetic_pv_benchmark",
  });

  const simV4Q = useQuery({
    queryKey: ["ov-sim-v4-kpis", assetCategory, provenanceFilter],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/asset-health-overview?dataset_id=synthetic_pv_benchmark&asset_category=${encodeURIComponent(assetCategory === "ALL" ? "PV_INVERTER" : assetCategory)}`
      ),
    enabled: (assetCategory === "ALL" || assetCategory === "PV_INVERTER") && datasetId !== "synthetic_pv_benchmark",
  });

  const simHubQ = useQuery({
    queryKey: ["ov-sim-hub-preview", resolution, corrMethod],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/analytics-hub?dataset_id=synthetic_pv_benchmark${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}&resolution=${resolution}&corr_method=${corrMethod}`
      ),
    enabled: (assetCategory === "ALL" || assetCategory === "PV_INVERTER") && datasetId !== "synthetic_pv_benchmark",
  });

  const txQ = useQuery({
    queryKey: ["tx-home"],
    queryFn: () => apiFetch("/api/v1/multi-asset/transformer-intelligence"),
    enabled: assetCategory === "POWER_TRANSFORMER",
  });

  const bessQ = useQuery({
    queryKey: ["bess-home", assetId],
    queryFn: () =>
      apiFetch(`/api/v1/multi-asset/bess-intelligence?cell_id=${encodeURIComponent(assetId !== "All Assets" ? assetId : "B0005")}&soh_eol=70`),
    enabled: assetCategory === "BESS",
  });

  if (v4Q.isLoading) return <LoadingPanel label="Loading multi-asset health, provenance & capability overview..." />;
  if (v4Q.error) return <ErrorPanel error={v4Q.error} />;

  const profile = v4Q.data?.profile || {};
  const rawKpis: any[] = v4Q.data?.kpis || [];
  const simKpiMap = new Map<string, any>(
    ((simV4Q.data?.kpis || []) as any[]).map((c: any) => [c.key, c])
  );
  const kpis: any[] = rawKpis.map((item: any) => {
    if (item.available && item.provenance !== "UNKNOWN") return item;
    const simItem = simKpiMap.get(item.key);
    if (simItem && simItem.available) {
      return {
        ...simItem,
        provenance: "SIMULATED",
        available: true,
        source_id: `SIMULATED PREVIEW · synthetic_pv_benchmark (${simItem.source_id})`,
        validation_status: "SIMULATED PREVIEW (synthetic_pv_benchmark)",
        unavailable_reason: null,
        tooltip: `${item.tooltip || ""} Displaying simulated preview because ${datasetId} omits required sensors.`,
      };
    }
    return item;
  });
  const activeCat = profile.asset_category || "PV_INVERTER";

  // Historical + Future NOW-split series for PV overview chart
  const hist: any[] = pvFcQ.data?.historical || [];
  const fcast: any[] = pvFcQ.data?.forecast || [];
  const nowTs = pvFcQ.data?.now_timestamp;
  const allTimes = [...hist.map((r) => r.timestamp), ...fcast.map((r) => r.timestamp)];
  const padHist = Array(fcast.length).fill(null);
  const padFut = Array(hist.length).fill(null);
  const meta = pvFcQ.data?.prediction_metadata || {};

  const assess = pvLegacyQ.data?.operating_assessment;
  const legacyCharts = pvLegacyQ.data?.charts || {};
  const engTs: any[] = legacyCharts.engineering_ts || [];
  const irrRel: any[] = legacyCharts.irradiance_temp_power || [];
  const derTimeline: any[] = legacyCharts.derating_events_timeline || [];
  const contribParams: any[] = legacyCharts.contributing_parameters || [];
  const effSupported = Boolean(legacyCharts.efficiency_supported);
  const effTs: any[] = legacyCharts.efficiency_ts || [];
  const simEffTs: any[] = simEffQ.data?.efficiency?.timeseries || [];
  const activeEffTs = effSupported && effTs.length > 0 ? effTs : simEffTs;
  const isEffSimPreview = !(effSupported && effTs.length > 0) && simEffTs.length > 0;
  const tjLimit: number | null = legacyCharts.tj_limit_c ?? null;
  const hasThermalTj = engTs.some((r) => r.junction_temp_c != null);
  const simThSeries: any[] = simThQ.data?.thermal_impact?.series || [];
  const simTjLimit: number | null = simThQ.data?.thermal_impact?.tj_limit_c ?? null;
  const pvoTrace: any[] = legacyCharts.predicted_vs_observed_derating || [];
  const hub = hubQ.data || {};
  const ranks = hub.rankings || {};
  const hm = hub.heatmaps || {};
  const elec = hub.electrical || {};
  const anom = hub.persistent_anomalies || {};
  const deratingStatSeries = hub.summary_statistics_table?.find((s: any) => s.parameter === "derating_pct") || null;
  const perInv: any[] = perfQ.data?.per_inverter || [];
  const fleetMap = hm.inverter_time?.fleet_series || {};
  const fleetTimes: string[] = hm.inverter_time?.cols || [];
  const fleetInvNames = Object.keys(fleetMap);
  const sevMap: Record<string, any> = Object.fromEntries((ranks.severity_ranking || []).map((r: any) => [r.inverter_id, r]));
  const dailyGen: any[] = perfQ.data?.daily_generation || [];
  const regimes: any[] = behQ.data?.regimes || [];
  const behScatter: any[] = behQ.data?.scatter_points || [];
  const txSeries: any[] = txQ.data?.telemetry_series || [];
  const bessSeries: any[] = bessQ.data?.cycle_series || [];

  return (
    <div className="space-y-5">
      {/* Dynamic Asset Profile Banner */}
      <SectionHeader
        title={
          activeCat === "PV_INVERTER" && (assetId === "All Assets" || !assetId)
            ? `PV Inverter Fleet Overview · All Inverters (${perInv.length || fleetInvNames.length || 3} Units)`
            : `Asset Health Overview · ${profile.asset_name || profile.asset_id} (${activeCat})`
        }
        subtitle={`Dataset: ${profile.dataset_id} · Active KPI Scope: ${pvLegacyQ.data?.selected_inverter || profile.asset_id} · Site: ${profile.site_name} ${profile.site_coordinates_verified ? "(Verified Coords)" : "(Coords Unavailable — Not Fabricated)"} · Module Status: ${profile.module_status}`}
        right={
          <div className="flex flex-wrap items-center gap-2">
            <ProvenanceBadge provenance={profile.dataset_id === "synthetic_pv_benchmark" ? "SIMULATED" : "MEASURED"} />
            <Badge tone="info">{(profile.components || []).length} Components</Badge>
            <button
              type="button"
              onClick={() => openImpactingDrawer("overview")}
              className="inline-flex items-center gap-1.5 rounded border border-[#0047AB]/45 bg-[#0047AB]/15 px-2.5 py-1 text-xs font-semibold text-[#0047AB] hover:bg-[#0047AB]/25 dark:border-[#82C8E5]/45 dark:text-[#82C8E5]"
            >
              <Sliders className="h-3.5 w-3.5" />
              Why / Impacting Parameters
            </button>
          </div>
        }
      />

      {profile.dataset_id === "synthetic_pv_benchmark" && (
        <AlertBanner
          tone="warn"
          title="SIMULATED BENCHMARK TRACK ACTIVE — Not Field Telemetry"
          message="This track renders synthetic proxy signals for pipeline & thermal software testing only. Never mix synthetic results with MEASURED public asset health."
        />
      )}

      {/* 8 Standardized Section 5 KPI Cards (Never Invented; Explicit Unavailable States) */}
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
        {kpis.map((item) => (
          <ProvenanceKpiCard
            key={item.key}
            item={item}
            onInspectImpact={(metricKey) => openImpactingDrawer(metricKey)}
          />
        ))}
      </div>

      {/* All-Inverters Fleet Cards & Multi-Inverter Side-by-Side Comparison (Always Visible on Overview!) */}
      {activeCat === "PV_INVERTER" && (
        <div className="space-y-4">
          <SectionHeader
            title={`All PV Inverters Fleet Summary & Comparative Performance (${perInv.length || fleetInvNames.length} Inverters)`}
            subtitle="Inspect all inverters side-by-side below or open any inverter's Individual Detailed Analysis page"
            right={
              <Link href="/fleet" className="rounded border border-[#0047AB]/45 px-2.5 py-1 text-xs font-semibold text-[#0047AB] hover:bg-[#0047AB]/10 dark:border-[#82C8E5]/45 dark:text-[#82C8E5]">
                Open Full Asset Fleet Registry →
              </Link>
            }
          />

          {hubQ.isLoading || perfQ.isLoading ? (
            <LoadingPanel label="Loading multi-inverter fleet comparison & severity metrics..." />
          ) : (
            <>
              {perInv.length > 0 && (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  {perInv.map((inv: any, idx: number) => {
                    const sv = sevMap[inv.inverter_id] || {};
                    return (
                      <div key={inv.inverter_id} className="aegis-card flex flex-col justify-between gap-2 p-3.5 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span
                              className="inline-block h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: AEGIS_CHART_PALETTE[idx % AEGIS_CHART_PALETTE.length] }}
                            />
                            <span className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">{inv.inverter_id}</span>
                          </div>
                          <Badge tone={(sv.provisional_severity_score || 0) >= 35 ? "warn" : "ok"}>
                            Severity: {sv.provisional_severity_score != null ? `${fmtNum(sv.provisional_severity_score, 1)}/100` : "N/A"}
                          </Badge>
                        </div>
                        <div className="grid grid-cols-2 gap-1.5 text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                          <div>Mean AC: <strong className="text-slate-900 dark:text-[#E8F1F8]">{fmtNum(inv.mean_ac_kw, 2)} kW</strong></div>
                          <div>Peak P95: <strong className="text-slate-900 dark:text-[#E8F1F8]">{fmtNum(inv.p95_ac_kw, 2)} kW</strong></div>
                          <div>Specific Yield: <strong className="text-slate-900 dark:text-[#E8F1F8]">{inv.specific_yield_kw_m2 != null ? `${fmtNum(inv.specific_yield_kw_m2, 4)} kW/m²` : "—"}</strong></div>
                          <div>Mean Derate: <strong className="text-slate-900 dark:text-[#E8F1F8]">{sv.mean_daytime_derating_pct != null ? `${fmtNum(sv.mean_daytime_derating_pct, 2)}%` : "—"}</strong></div>
                        </div>
                        <div className="flex items-center justify-between border-t border-[#6D8196]/20 pt-2">
                          <span className="text-[10px] text-[#6D8196]">{fmtNum(inv.rows, 0)} intervals · {sv.weight_coverage_pct ?? 100}% weight cov.</span>
                          <Link
                            href={`/assets/${encodeURIComponent(inv.inverter_id)}`}
                            className="rounded bg-[#0047AB] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#00398A]"
                          >
                            Detailed Analysis →
                          </Link>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}

              {fleetTimes.length > 0 && fleetInvNames.length > 0 && (
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                  <EChart
                    title={`All Inverters AC Output Comparison Over Time (${resolution.toUpperCase()})`}
                    subtitle={`Multi-inverter comparison across ${fleetInvNames.join(", ")} · Mean ${hm.metric || "ac_power_kw"} [${hm.metric_unit || "kW"}] per UTC bucket`}
                    footerNote="Directly tracks peer divergence across all fleet inverters; sustained gaps below peers indicate unit-specific derating or soiling."
                    provenance={pvFcQ.data?.historical_provenance || "MEASURED"}
                    height={300}
                    option={{
                      legend: { top: 2, type: "scroll" },
                      xAxis: { type: "category", data: fleetTimes, name: "UTC Bucket", nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "value", name: `${hm.metric || "ac_power_kw"} (${hm.metric_unit || "kW"})` },
                      dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                      series: fleetInvNames.map((invName, idx) => ({
                        name: invName,
                        type: "line",
                        showSymbol: false,
                        itemStyle: { color: AEGIS_CHART_PALETTE[idx % AEGIS_CHART_PALETTE.length] },
                        lineStyle: { color: AEGIS_CHART_PALETTE[idx % AEGIS_CHART_PALETTE.length], width: 2 },
                        data: fleetMap[invName],
                      })),
                    }}
                  />

                  <EChart
                    title="All Inverters Mean vs Peak (P95) Power & Specific Yield"
                    subtitle="Compares operating utilization and normalized area yield (kW/m²) across all inverters"
                    footerNote="Specific yield accounts for configured rack aperture area; peer drops highlight unit-level losses."
                    provenance={pvFcQ.data?.historical_provenance || "MEASURED"}
                    height={300}
                    option={{
                      legend: { top: 2 },
                      xAxis: { type: "category", data: perInv.map((r) => r.inverter_id), name: "Inverter ID", nameLocation: "middle", nameGap: 24 },
                      yAxis: [{ type: "value", name: "Power (kW)" }, { type: "value", name: "Specific Yield (kW/m²)" }],
                      series: [
                        { name: "Mean AC Power (kW)", type: "bar", itemStyle: { color: "#0047AB" }, data: perInv.map((r) => r.mean_ac_kw) },
                        { name: "Peak P95 Power (kW)", type: "bar", itemStyle: { color: "#0F766E" }, data: perInv.map((r) => r.p95_ac_kw) },
                        { name: "Specific Yield (kW/m²)", type: "line", yAxisIndex: 1, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", width: 2.2 }, data: perInv.map((r) => r.specific_yield_kw_m2) },
                      ],
                    }}
                  />
                </div>
              )}
            </>
          )}
        </div>
      )}

      {/* Asset-Specific Engineering Graphs */}
      {activeCat === "PV_INVERTER" && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <EChart
            title="PV Output Power & Horizon Forecast (Historical <= NOW | Forecast > NOW)"
            subtitle={`Inverter ${pvFcQ.data?.selected_inverter || "ALL"} · Reference: ${meta.model_id || "Hybrid Physics + ML"} (${hist.length} historical points + ${fcast.length} forward horizon steps)`}
            footerNote="Measured & derived historical AC power terminates strictly at the red vertical NOW marker; dashed forecast begins strictly after NOW."
            provenance={pvFcQ.data?.historical_provenance || "MEASURED"}
            height={310}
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
                  lineStyle: { color: "#0047AB", width: 2.2 },
                  data: [...hist.map((r) => r.measured_ac_kw), ...padHist],
                  markLine: nowTs
                    ? {
                        silent: true,
                        symbol: "none",
                        label: { formatter: "NOW", color: "#B91C1C", fontWeight: "bold" },
                        lineStyle: { color: "#B91C1C", type: "dashed", width: 2 },
                        data: [{ xAxis: nowTs }],
                      }
                    : undefined,
                },
                {
                  name: "Expected AC (DERIVED)",
                  type: "line",
                  showSymbol: false,
                  itemStyle: { color: "#0F766E" },
                  lineStyle: { color: "#0F766E", width: 1.8 },
                  data: [...hist.map((r) => r.expected_ac_kw), ...padHist],
                },
                {
                  name: "Predicted AC > NOW",
                  type: "line",
                  showSymbol: true,
                  symbolSize: 5,
                  itemStyle: { color: "#4F46E5" },
                  lineStyle: { color: "#4F46E5", type: "dashed", width: 2.2 },
                  data: [...padFut, ...fcast.map((r) => r.predicted_ac_kw)],
                },
              ],
            }}
          />

          <EChart
            title="Derating Percentage & Conformal Uncertainty (> NOW)"
            subtitle={`Formula: (Expected AC - Actual AC) / Expected AC × 100 · Horizon: ${meta.horizon || "30 min"}`}
            footerNote="Positive derating indicates output below meteorological expectation; dotted envelope shows 90% conformal uncertainty expanding with horizon √h."
            provenance="DERIVED"
            height={310}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: allTimes, name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
              yAxis: { type: "value", name: "Derating (%)" },
              dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
              series: [
                {
                  name: "Historical Derating (DERIVED)",
                  type: "line",
                  showSymbol: false,
                  itemStyle: { color: "#0F766E" },
                  lineStyle: { color: "#0F766E", width: 2 },
                  data: [...hist.map((r) => r.derating_pct), ...padHist],
                  markLine: nowTs
                    ? {
                        silent: true,
                        symbol: "none",
                        label: { formatter: "NOW", color: "#B91C1C" },
                        lineStyle: { color: "#B91C1C", type: "dashed", width: 2 },
                        data: [{ xAxis: nowTs }],
                      }
                    : undefined,
                },
                {
                  name: "Forecast 90% Upper",
                  type: "line",
                  showSymbol: false,
                  lineStyle: { opacity: 0.35, color: "#4F46E5", type: "dotted" },
                  data: [...padFut, ...fcast.map((r) => r.ci_high_pct)],
                },
                {
                  name: "Forecast Derating (PREDICTED)",
                  type: "line",
                  showSymbol: true,
                  symbolSize: 5,
                  itemStyle: { color: "#4F46E5" },
                  lineStyle: { color: "#4F46E5", type: "dashed", width: 2.2 },
                  data: [...padFut, ...fcast.map((r) => r.predicted_derating_pct)],
                },
                {
                  name: "Forecast 90% Lower",
                  type: "line",
                  showSymbol: false,
                  lineStyle: { opacity: 0.35, color: "#4F46E5", type: "dotted" },
                  data: [...padFut, ...fcast.map((r) => r.ci_low_pct)],
                },
              ],
            }}
          />

          {/* Preserved Historical Executive Overview Charts */}
          <EChart
            title="Estimated Power Loss Over Time (Historical)"
            subtitle="Loss (kW) = max(0, Expected AC Power - Measured AC Power) during comparable daytime intervals"
            footerNote="Integrates lost active power into episode lost energy (kWh); excludes nighttime/sub-threshold intervals."
            provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "DERIVED"}
            height={300}
            option={{
              legend: { top: 2 },
              xAxis: { type: "category", data: engTs.map((r) => String(r.timestamp).slice(0, 16)), name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
              yAxis: { type: "value", name: "Power Loss (kW)" },
              dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
              series: [
                {
                  name: "Power Loss (kW)",
                  type: "line",
                  showSymbol: false,
                  itemStyle: { color: "#B91C1C" },
                  lineStyle: { color: "#B91C1C", width: 2 },
                  areaStyle: { opacity: 0.16, color: "#B91C1C" },
                  data: engTs.map((r) => r.power_loss_kw),
                },
              ],
            }}
          />

          <EChart
            title="Irradiance, Ambient Temperature & Inverter Output Relationship"
            subtitle={`3-Variable Coupling (n=${irrRel.length} points) · Point color encodes Ambient Temp (°C)`}
            footerNote="Illustrates physical PV output sensitivity to plane-of-array irradiance (W/m²) and ambient thermal derating (°C)."
            provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "MEASURED"}
            height={310}
            option={{
              tooltip: { trigger: "item" },
              legend: { top: 2 },
              grid: { left: 56, right: 66, top: 44, bottom: 48, containLabel: true },
              xAxis: { type: "value", name: "POA Irradiance (W/m²)", nameLocation: "middle", nameGap: 26 },
              yAxis: { type: "value", name: "AC Power (kW)" },
              visualMap: {
                min: 5,
                max: 45,
                dimension: 2,
                orient: "vertical",
                right: 4,
                top: "middle",
                text: ["45°C", "5°C"],
                calculable: true,
                inRange: { color: ["#0047AB", "#82C8E5", "#D97706", "#B91C1C"] },
              },
              series: [
                {
                  name: "Measured [Irr, AC, Ta°C]",
                  type: "scatter",
                  symbolSize: 5,
                  data: irrRel.map((r) => [r.irradiance_wm2, r.ac_power_kw, r.ambient_temp_c ?? 25]),
                },
                {
                  name: "Expected Baseline (kW)",
                  type: "scatter",
                  symbolSize: 4,
                  itemStyle: { color: "#0F766E", opacity: 0.65 },
                  data: irrRel.map((r) => [r.irradiance_wm2, r.expected_ac_kw]),
                },
              ],
            }}
          />

          <EChart
            title="Derating Severity & Episode Energy Loss Timeline"
            subtitle={`${derTimeline.length} sustained episodes exceeding policy consecutive-interval gate`}
            footerNote="Bars show Peak Derating (%) per episode; crimson line overlays Cumulative Energy Loss (kWh)."
            provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "DERIVED"}
            height={300}
            option={{
              legend: { top: 2 },
              xAxis: { type: "category", data: derTimeline.map((e) => String(e.start).slice(5, 16)), name: "Episode Start (UTC)", nameLocation: "middle", nameGap: 26 },
              yAxis: [{ type: "value", name: "Peak Derating (%)" }, { type: "value", name: "Energy Loss (kWh)" }],
              series: [
                {
                  name: "Peak Derating (%)",
                  type: "bar",
                  itemStyle: { color: "#D97706" },
                  data: derTimeline.map((e) => e.peak_derating_pct),
                },
                {
                  name: "Lost Energy (kWh)",
                  type: "line",
                  yAxisIndex: 1,
                  itemStyle: { color: "#B91C1C" },
                  lineStyle: { color: "#B91C1C", width: 2 },
                  data: derTimeline.map((e) => e.energy_loss_kwh),
                },
              ],
            }}
          />

          <EChart
            title="Top Contributing Parameters & Statistical Associations"
            subtitle="Magnitude of empirical association |r| with next-interval derating across comparable observations"
            footerNote="Empirical correlation highlights co-varying operating factors; physical causality requires thermal/DC boundary validation."
            provenance="DERIVED"
            height={300}
            option={{
              legend: { top: 2 },
              xAxis: { type: "value", name: "|Correlation| with Derating", nameLocation: "middle", nameGap: 26 },
              yAxis: {
                type: "category",
                data: [...contribParams].reverse().map((p) => p.display_name),
                axisLabel: { fontSize: 10 },
              },
              series: [
                {
                  name: "|Correlation| Magnitude",
                  type: "bar",
                  itemStyle: { color: "#0047AB" },
                  data: [...contribParams].reverse().map((p) => p.abs_importance),
                },
              ],
            }}
          />

          {/* Chart 4 (Executive Overview #4): IGBT Junction, Heatsink & Ambient Temperature vs Time */}
          <div className="flex flex-col gap-2">
            <EChart
              title={
                hasThermalTj
                  ? "IGBT Junction, Heatsink & Ambient Temp vs Time (with Thermal Limit)"
                  : simThSeries.length > 0
                  ? "IGBT Junction, Heatsink & Ambient Temp — Simulated Preview (synthetic_pv_benchmark)"
                  : "Ambient Boundary Temp vs Time (IGBT Tj & Heatsink WITHHELD — Sensors Absent)"
              }
              subtitle={
                hasThermalTj
                  ? `Shows simulated Tj, heatsink Th & ambient Ta boundaries${tjLimit != null ? ` with Tj_max = ${tjLimit}°C limit` : ""}`
                  : simThSeries.length > 0
                  ? `Measured IGBT/heatsink absent in ${datasetId} — displaying SIMULATED Tj, Th, Ta & Tj_max=${simTjLimit ?? 115}°C from synthetic_pv_benchmark`
                  : "Only meteorological Ambient Temp is measured in zenodo_17775544; IGBT Tj/Th remain withheld"
              }
              footerNote={
                hasThermalTj || simThSeries.length > 0
                  ? "STRICT PROVENANCE: IGBT Tj & Th derive from synthetic_pv_benchmark (SIMULATED), NOT zenodo_17775544 measured SCADA."
                  : "Missing internal NTC/IGBT signals are NEVER invented on public SCADA tracks."
              }
              provenance={
                hasThermalTj
                  ? pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY"
                    ? "SIMULATED"
                    : "MEASURED"
                  : simThSeries.length > 0
                  ? "SIMULATED PREVIEW"
                  : "MEASURED"
              }
              height={295}
              option={{
                legend: { top: 2, type: "scroll" },
                xAxis: {
                  type: "category",
                  data: (hasThermalTj || simThSeries.length === 0 ? engTs : simThSeries).map((r) => String(r.timestamp).slice(0, 16)),
                  name: "UTC Timestamp",
                  nameLocation: "middle",
                  nameGap: 26,
                },
                yAxis: { type: "value", name: "Temp (°C)" },
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series:
                  hasThermalTj || simThSeries.length > 0
                    ? [
                        {
                          name: hasThermalTj ? "IGBT Junction Tj (°C)" : "Simulated Tj (°C)",
                          type: "line" as const,
                          showSymbol: false,
                          itemStyle: { color: "#B91C1C" },
                          lineStyle: { color: "#B91C1C", width: 2, type: hasThermalTj ? "solid" : "dashed" },
                          data: (hasThermalTj ? engTs : simThSeries).map((r) => r.junction_temp_c),
                          markLine:
                            (hasThermalTj ? tjLimit : simTjLimit) != null
                              ? {
                                  silent: true,
                                  label: { formatter: `Tj_max ${(hasThermalTj ? tjLimit : simTjLimit) as number}°C`, color: "#B91C1C" },
                                  lineStyle: { color: "#B91C1C", type: "dashed" as const, width: 1.8 },
                                  data: [{ yAxis: (hasThermalTj ? tjLimit : simTjLimit) as number }],
                                }
                              : undefined,
                        },
                        {
                          name: hasThermalTj ? "Heatsink Th (°C)" : "Simulated Th (°C)",
                          type: "line" as const,
                          showSymbol: false,
                          itemStyle: { color: "#D97706" },
                          lineStyle: { color: "#D97706", width: 1.8, type: hasThermalTj ? "solid" : "dashed" },
                          data: (hasThermalTj ? engTs : simThSeries).map((r) => r.heatsink_temp_c),
                        },
                        {
                          name: "Ambient Temp Ta (°C)",
                          type: "line",
                          showSymbol: false,
                          itemStyle: { color: "#0047AB" },
                          lineStyle: { color: "#0047AB", width: 1.8 },
                          data: (hasThermalTj ? engTs : simThSeries).map((r) => r.ambient_temp_c),
                        },
                      ]
                    : [
                        {
                          name: "Ambient Temp Ta (°C)",
                          type: "line",
                          showSymbol: false,
                          itemStyle: { color: "#0047AB" },
                          lineStyle: { color: "#0047AB", width: 1.8 },
                          data: engTs.map((r) => r.ambient_temp_c),
                        },
                      ],
              }}
            />
            <div className="flex justify-end">
              <Link href="/thermal" className="rounded border border-[#0047AB]/45 px-2.5 py-1 text-xs font-semibold text-[#0047AB] hover:bg-[#0047AB]/10 dark:border-[#82C8E5]/45 dark:text-[#82C8E5]">
                Open Thermal Intelligence Workspace →
              </Link>
            </div>
          </div>

          {/* Chart 5 (Executive Overview #5): Conversion Efficiency Over Time */}
          {activeEffTs.length > 0 ? (
            <div className="flex flex-col gap-2">
              <EChart
                title={
                  isEffSimPreview
                    ? "Conversion Efficiency Over Time (%) — Simulated Preview (synthetic_pv_benchmark)"
                    : "Conversion Efficiency Over Time (%)"
                }
                subtitle={
                  isEffSimPreview
                    ? `Measured dc_power_kw absent in ${datasetId} — displaying SIMULATED η = (P_AC / P_DC) × 100 from synthetic_pv_benchmark`
                    : "Formula: η = (P_AC / P_DC) × 100 [%] · Computed strictly where simultaneous P_DC > 1.0 kW"
                }
                footerNote={
                  isEffSimPreview
                    ? "STRICT PROVENANCE: Curve originates from synthetic_pv_benchmark (SIMULATED), NOT zenodo_17775544 measured SCADA."
                    : "Compare efficiency trend against load fraction and ambient temperature before inferring permanent converter degradation."
                }
                provenance={isEffSimPreview ? "SIMULATED PREVIEW" : pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "DERIVED"}
                height={295}
                option={{
                  legend: { top: 2 },
                  xAxis: { type: "category", data: activeEffTs.map((r) => String(r.timestamp).slice(0, 16)), name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                  yAxis: { type: "value", name: "Efficiency (%)", min: 82, max: 100 },
                  dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                  series: [
                    {
                      name: isEffSimPreview ? "Simulated Efficiency (%)" : "Conversion Efficiency (%)",
                      type: "line",
                      showSymbol: false,
                      itemStyle: { color: isEffSimPreview ? "#D97706" : "#0F766E" },
                      lineStyle: { color: isEffSimPreview ? "#D97706" : "#0F766E", width: 2, type: isEffSimPreview ? "dashed" : "solid" },
                      data: activeEffTs.map((r) => r.efficiency_pct),
                    },
                    {
                      name: "Reference Baseline (%)",
                      type: "line",
                      showSymbol: false,
                      itemStyle: { color: "#0047AB" },
                      lineStyle: { color: "#0047AB", type: "dashed", width: 1.8 },
                      data: activeEffTs.map((r) => r.reference_efficiency_pct),
                    },
                  ],
                }}
              />
              <div className="flex justify-end">
                <Link href="/efficiency" className="rounded border border-[#0047AB]/45 px-2.5 py-1 text-xs font-semibold text-[#0047AB] hover:bg-[#0047AB]/10 dark:border-[#82C8E5]/45 dark:text-[#82C8E5]">
                  Open Conversion Efficiency Workspace →
                </Link>
              </div>
            </div>
          ) : (
            <div className="aegis-card flex flex-col justify-between p-4 text-xs">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-800 dark:text-[#E8F1F8]">Conversion Efficiency Over Time (%)</span>
                  <ProvenanceBadge provenance="UNKNOWN" />
                </div>
                <p className="mt-2 text-[#6D8196] dark:text-[#9EB0C2]">
                  <strong>WITHHELD — DC Input Telemetry Absent:</strong> Direct conversion efficiency (η = P_AC / P_DC × 100%) requires valid measured <code>dc_power_kw</code> and <code>ac_power_kw</code>. Public dataset <code>zenodo_17775544</code> omits DC bus telemetry.
                </p>
              </div>
              <div className="mt-3 flex justify-end">
                <Link href="/efficiency" className="rounded border border-[#0047AB]/45 px-2.5 py-1 font-semibold text-[#0047AB] hover:bg-[#0047AB]/10 dark:border-[#82C8E5]/45 dark:text-[#82C8E5]">
                  Open Conversion Efficiency Workspace →
                </Link>
              </div>
            </div>
          )}

          {/* Chart 9 (Executive Overview #9): Predicted vs Observed Derating (Chronological Validation) */}
          {pvoTrace.length > 0 && (
            <div className="xl:col-span-2">
              <EChart
                title="Predicted vs Observed Derating (Chronological 75/25 Holdout Validation)"
                subtitle={`Out-of-sample test validation (${pvoTrace.length} recent holdout steps) · Model MAE=${fmtNum(meta.validation_metrics?.mae_pct, 2)}% · R²=${fmtNum(meta.validation_metrics?.r2, 3)}`}
                footerNote="Directly compares model predicted derating (%) against actual observed derating (%) on held-out chronological timestamps with 90% conformal PI bounds."
                provenance="PREDICTED"
                height={310}
                option={{
                  legend: { top: 2, type: "scroll" },
                  xAxis: { type: "category", data: pvoTrace.map((r) => String(r.timestamp).slice(0, 16)), name: "Validation UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                  yAxis: { type: "value", name: "Derating (%)" },
                  dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                  series: [
                    {
                      name: "Observed Derating (%)",
                      type: "line",
                      showSymbol: false,
                      itemStyle: { color: "#0047AB" },
                      lineStyle: { color: "#0047AB", width: 2 },
                      data: pvoTrace.map((r) => r.observed_derating_pct),
                    },
                    {
                      name: "Predicted Derating (%)",
                      type: "line",
                      showSymbol: false,
                      itemStyle: { color: "#D97706" },
                      lineStyle: { color: "#D97706", type: "dashed", width: 2.1 },
                      data: pvoTrace.map((r) => r.predicted_derating_pct),
                    },
                    {
                      name: "90% PI Upper",
                      type: "line",
                      showSymbol: false,
                      lineStyle: { color: "#6D8196", type: "dotted", opacity: 0.45 },
                      data: pvoTrace.map((r) => r.ci_high),
                    },
                    {
                      name: "90% PI Lower",
                      type: "line",
                      showSymbol: false,
                      lineStyle: { color: "#6D8196", type: "dotted", opacity: 0.45 },
                      data: pvoTrace.map((r) => r.ci_low),
                    },
                  ],
                }}
              />
            </div>
          )}

          {/* EXTENDED OVERVIEW ANALYTICS SUITE: Rankings, Multi-Resolution Stats, Heatmaps & 8-Class Anomalies */}
          <div className="xl:col-span-2 space-y-4 pt-2">
            <SectionHeader
              title="Comprehensive Fleet, Multi-Resolution Statistical, Heatmap & Anomaly Overview"
              subtitle="All downstream electrical, distribution, unit-grouped slope, heatmap & 8-class anomaly views accessible directly from Executive Overview and expanded on their dedicated pages"
              right={
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <label className="text-[#6D8196] dark:text-[#9EB0C2]">
                    Resolution:
                    <select
                      value={resolution}
                      onChange={(e) => setResolution(e.target.value as any)}
                      aria-label="Overview Extended Resolution"
                      className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
                    >
                      <option value="hourly">Hourly</option>
                      <option value="daily">Daily</option>
                      <option value="weekly">Weekly</option>
                      <option value="monthly">Monthly</option>
                    </select>
                  </label>
                  <label className="text-[#6D8196] dark:text-[#9EB0C2]">
                    Correlation:
                    <select
                      value={corrMethod}
                      onChange={(e) => setCorrMethod(e.target.value as any)}
                      aria-label="Overview Correlation Method"
                      className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
                    >
                      <option value="pearson">Pearson (r)</option>
                      <option value="spearman">Spearman (ρ)</option>
                    </select>
                  </label>
                </div>
              }
            />

            <div className="aegis-card flex flex-wrap gap-1.5 p-2.5 text-xs" role="tablist">
              {[
                { id: "fleet_rankings", label: "Fleet Severity, Yield & Unit Slopes" },
                { id: "stats_iqr", label: "Multi-Resolution Stats, IQR/MAD & Boxplots" },
                { id: "heatmaps", label: "Heatmaps & Correlation Matrix (All 4)" },
                { id: "anomalies_residuals", label: "8-Class Anomalies, Regimes & Residual Errors" },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={ovExtTab === t.id}
                  onClick={() => setOvExtTab(t.id as OverviewExtTab)}
                  className={
                    ovExtTab === t.id
                      ? "rounded bg-[#0047AB] px-3 py-1.5 font-semibold text-white"
                      : "rounded border border-[#6D8196]/40 px-3 py-1.5 font-medium text-slate-700 hover:border-[#0047AB] dark:text-[#CBD5E1]"
                  }
                >
                  {t.label}
                </button>
              ))}
            </div>

            {hubQ.isLoading || perfQ.isLoading ? (
              <LoadingPanel label="Loading multi-resolution fleet rankings, IQR bands & heatmaps..." />
            ) : (
            <>
            {ovExtTab === "fleet_rankings" && (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <EChart
                  title="Inverter Provisional Severity Ranking (0–100 Screening Scale)"
                  subtitle={`Formula: ${ranks.severity_methodology?.formula || "Weighted sum over available indicators"}`}
                  footerNote={ranks.severity_methodology?.missing_data_rule || "Absent thermal/efficiency inputs are NEVER zero-filled; weights renormalize strictly over measured channels."}
                  provenance={ranks.severity_methodology?.provenance || "DERIVED"}
                  height={280}
                  option={{
                    xAxis: { type: "value", name: "Severity Score (0-100)", min: 0, max: 100, nameLocation: "middle", nameGap: 26 },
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

                <EChart
                  title="Peer Inverter Mean vs Peak (P95) AC Output Power (kW)"
                  subtitle="Compares fleet generation capacity across peer inverters"
                  footerNote="Highlights systemic inverter imbalance vs isolated unit underperformance."
                  provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "MEASURED"}
                  height={280}
                  option={{
                    legend: { top: 2 },
                    xAxis: { type: "category", data: perInv.map((r) => r.inverter_id), name: "Inverter Asset", nameLocation: "middle", nameGap: 24 },
                    yAxis: { type: "value", name: "AC Power (kW)" },
                    series: [
                      { name: "Mean AC Power (kW)", type: "bar", itemStyle: { color: "#0047AB" }, data: perInv.map((r) => r.mean_ac_kw) },
                      { name: "P95 Peak Power (kW)", type: "bar", itemStyle: { color: "#0F766E" }, data: perInv.map((r) => r.p95_ac_kw) },
                    ],
                  }}
                />

                <EChart
                  title="Operating-Condition Impact (Mean AC Output by Irradiance Bin)"
                  subtitle="Stratifies observed inverter output across meteorological solar irradiance bands"
                  footerNote="Sparse bins (n < 5) excluded cleanly."
                  provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "MEASURED"}
                  height={270}
                  option={{
                    xAxis: { type: "value", name: "Mean AC Power (kW)", nameLocation: "middle", nameGap: 26 },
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

                {Object.entries(ranks.trend_slopes_by_unit || {}).slice(0, 1).map(([unitKey, rows]: [string, any]) => (
                  <EChart
                    key={unitKey}
                    title={`Elapsed-Time OLS Trend Slopes — Group [${unitKey}]`}
                    subtitle={`Exact time-elapsed OLS b = Σ(t-t̄)(y-ȳ)/Σ(t-t̄)² · Separated strictly by compatible unit (${unitKey})`}
                    footerNote="Positive or negative statistical window slope is distinct from irreversible component ageing."
                    provenance="DERIVED"
                    height={270}
                    option={{
                      xAxis: { type: "value", name: unitKey, nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "category", data: [...rows].reverse().map((r: any) => `${r.inverter_id} · ${r.display_name}`), axisLabel: { fontSize: 10 } },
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

                <div className="xl:col-span-2">
                  <SlopeEfficiencyAndDriverGrid ranks={ranks} simRanks={simHubQ.data?.rankings} titlePrefix="Fleet" />
                </div>
              </div>
            )}

            {ovExtTab === "stats_iqr" && (
              <div className="space-y-4">
                <StatMetaStrip statData={elec.active_power} />
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                  <StatisticalBandChart statData={elec.active_power} provenance={pvFcQ.data?.historical_provenance || "MEASURED"} />
                  <BoxplotChart statData={elec.active_power} provenance={pvFcQ.data?.historical_provenance || "MEASURED"} />
                  {elec.active_power?.supported && (
                    <EChart
                      title={`Rolling IQR, MAD & Bucket MAD-Outliers (${resolution.toUpperCase()})`}
                      subtitle="IQR = Q3 - Q1 · MAD = median(|x - median(x)|) · Flagged when |x - med| / (1.4826 * MAD) > 3.5"
                      footerNote="IQR and MAD describe empirical spread without Gaussian assumptions."
                      provenance="DERIVED"
                      height={290}
                      option={{
                        legend: { top: 2 },
                        xAxis: { type: "category", data: (elec.active_power.buckets || []).map((b: any) => b.timestamp) },
                        yAxis: [{ type: "value", name: "kW" }, { type: "value", name: "Outlier Count" }],
                        dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                        series: [
                          { name: "Rolling IQR (kW)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, data: (elec.active_power.buckets || []).map((b: any) => b.rolling_iqr) },
                          { name: "Rolling MAD (kW)", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, data: (elec.active_power.buckets || []).map((b: any) => b.rolling_mad) },
                          { name: "Outliers / Bucket", type: "bar", yAxisIndex: 1, itemStyle: { color: "#D97706", opacity: 0.7 }, data: (elec.active_power.buckets || []).map((b: any) => b.anomaly_count) },
                        ],
                      }}
                    />
                  )}
                  {deratingStatSeries && (
                    <EChart
                      title="Derating Distribution Quartile Summary (Overall Window)"
                      subtitle={`Valid n=${deratingStatSeries.valid_count} · Median=${deratingStatSeries.median}% · IQR=${deratingStatSeries.iqr}% · MAD=${deratingStatSeries.mad}%`}
                      footerNote="Distribution bounds (Q1–Q3) quantify spread of observed daytime derating episodes."
                      provenance="DERIVED"
                      height={290}
                      option={{
                        tooltip: { trigger: "item" },
                        xAxis: { type: "category", data: ["Observed Derating (%)"] },
                        yAxis: { type: "value", name: "Derating (%)" },
                        series: [
                          {
                            name: "Min / Q1 / Med / Q3 / Max",
                            type: "boxplot",
                            itemStyle: { color: "#82C8E5", borderColor: "#0047AB", borderWidth: 1.5 },
                            data: [[deratingStatSeries.min, deratingStatSeries.q1, deratingStatSeries.median, deratingStatSeries.q3, deratingStatSeries.max]],
                          },
                        ],
                      }}
                    />
                  )}
                </div>
              </div>
            )}

            {ovExtTab === "heatmaps" && (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <HeatmapChart
                  title={`Inverter × Time Heatmap (${hm.metric} [${hm.metric_unit || ""}], ${resolution})`}
                  rows={hm.inverter_time?.rows || []}
                  cols={hm.inverter_time?.cols || []}
                  cells={hm.inverter_time?.cells || []}
                  provenance={pvFcQ.data?.historical_provenance || "MEASURED"}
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
                  provenance={pvFcQ.data?.historical_provenance || "MEASURED"}
                />
                <HeatmapChart
                  title="Inverter × Provisional Severity Indicator Matrix (0–100)"
                  rows={hm.severity_matrix?.rows || []}
                  cols={hm.severity_matrix?.cols || []}
                  cells={hm.severity_matrix?.cells || []}
                  minVal={0}
                  maxVal={100}
                  provenance="DERIVED"
                />
              </div>
            )}

            {ovExtTab === "anomalies_residuals" && (
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <EChart
                  title="8-Class Persistent Change & Anomaly Event Frequency"
                  subtitle={`${(anom.events || []).length} events scanned across active signals (CUSUM, EWMA Drift, MAD Persistence, Flatline DQ)`}
                  footerNote={anom.provenance_note || "Separates transient single-point spikes from persistent anomalies & DQ faults."}
                  provenance={anom.synthetic_flag ? "SIMULATED" : "DERIVED"}
                  height={290}
                  option={{
                    xAxis: { type: "value", name: "Event Count", nameLocation: "middle", nameGap: 26 },
                    yAxis: { type: "category", data: Object.keys(anom.taxonomy_counts || {}).reverse(), axisLabel: { fontSize: 10 } },
                    series: [
                      {
                        name: "Detected Events",
                        type: "bar",
                        data: Object.entries(anom.taxonomy_counts || {}).reverse().map(([k, v]: any, i) => ({
                          value: v,
                          itemStyle: { color: k.includes("PERSISTENT") || k.includes("DEGRADATION") ? "#B91C1C" : AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length] },
                        })),
                      },
                    ],
                  }}
                />

                <EChart
                  title="Daytime Operating Regimes (KMeans k=4 Discovery)"
                  subtitle="Isolates meteorological irradiance regimes from anomalous underperformance"
                  footerNote="Low-irradiance ramps and cloud transients are clustered cleanly before attributing physical faults."
                  provenance="DERIVED"
                  height={290}
                  option={{
                    legend: { type: "scroll", top: 2, data: regimes.map((r) => r.regime) },
                    grid: { left: 56, right: 22, top: 48, bottom: 48, containLabel: true },
                    xAxis: { type: "value", name: "Irradiance (W/m²)", nameLocation: "middle", nameGap: 26 },
                    yAxis: { type: "value", name: "AC Power (kW)" },
                    series: regimes.map((r, i) => ({
                      name: r.regime,
                      type: "scatter",
                      symbolSize: 5,
                      itemStyle: { color: AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length], opacity: 0.78 },
                      data: behScatter.filter((p) => p.regime === r.regime).map((p) => [p.irradiance_wm2, p.ac_power_kw]),
                    })),
                  }}
                />

                {pvoTrace.length > 0 && (
                  <EChart
                    title="Holdout Derating Prediction Error (Observed - Predicted %)"
                    subtitle="Residual trace across held-out validation intervals (0% = exact agreement)"
                    footerNote="Positive error means actual derating exceeded prediction; negative error means model over-predicted derating."
                    provenance="PREDICTED"
                    height={280}
                    option={{
                      xAxis: { type: "category", data: pvoTrace.map((r) => String(r.timestamp).slice(0, 16)), name: "Validation UTC", nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "value", name: "Error (Δ %)" },
                      series: [
                        {
                          name: "Observed - Predicted (%)",
                          type: "bar",
                          data: pvoTrace.map((r) => {
                            const err = Number(((r.observed_derating_pct ?? 0) - (r.predicted_derating_pct ?? 0)).toFixed(2));
                            return { value: err, itemStyle: { color: Math.abs(err) > 20 ? "#B91C1C" : "#0047AB" } };
                          }),
                        },
                      ],
                    }}
                  />
                )}

                    {dailyGen.slice(-60).length > 0 && (
                  <EChart
                    title="Daily Energy Generation Across Fleet (kWh)"
                    subtitle="Latest 60 inverter-day integrated active energy totals"
                    footerNote="Computed by trapezoid/interval power integration across valid daytime SCADA timestamps."
                    provenance="DERIVED"
                    height={280}
                    option={{
                      xAxis: { type: "category", data: dailyGen.slice(-60).map((r) => `${r.date} (${r.inverter_id})`), axisLabel: { rotate: 28, fontSize: 9 } },
                      yAxis: { type: "value", name: "Energy (kWh)" },
                      series: [{ name: "Daily kWh", type: "bar", itemStyle: { color: "#0F766E" }, data: dailyGen.slice(-60).map((r) => r.energy_kwh) }],
                    }}
                  />
                )}
              </div>
            )}
            </>
            )}
          </div>
        </div>
      )}

      {activeCat === "POWER_TRANSFORMER" && (
        <div className="space-y-4">
          <EChart
            title="ETTh2 Measured Top-Oil Temperature & Useful Load (Winding Hot-Spot Withheld — IEC Params Absent)"
            provenance="MEASURED"
            height={310}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: txSeries.map((r) => String(r.timestamp).slice(0, 13)) },
              yAxis: [{ type: "value", name: "Temp (°C)" }, { type: "value", name: "HUFL Load" }],
              series: [
                { name: "Top-Oil Temp (°C) [MEASURED]", type: "line", showSymbol: false, lineStyle: { color: "#0047AB", width: 2.2 }, data: txSeries.map((r) => r.top_oil_temp_c) },
                { name: "HUFL Useful Load [MEASURED]", type: "line", yAxisIndex: 1, showSymbol: false, lineStyle: { color: "#0F766E", width: 1.8 }, data: txSeries.map((r) => r.hufl_high_useful_load) },
              ],
            }}
          />
          <div className="flex justify-end">
            <Link href="/transformers" className="rounded bg-[#0047AB] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#00398A]">
              Open Full Transformer Intelligence Workspace →
            </Link>
          </div>
        </div>
      )}

      {activeCat === "BESS" && (
        <div className="space-y-4">
          <EChart
            title={`NASA 18650 Cell ${profile.asset_id} Measured SOH Trajectory & 70% Engineering EOL Boundary`}
            provenance="MEASURED"
            height={310}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: bessSeries.map((r) => r.cycle_index), name: "Cycle" },
              yAxis: { type: "value", name: "SOH (%)", min: 55, max: 105 },
              series: [
                {
                  name: "Measured SOH (%)",
                  type: "line",
                  showSymbol: false,
                  lineStyle: { color: "#0047AB", width: 2.4 },
                  data: bessSeries.map((r) => r.soh_pct),
                  markLine: { silent: true, data: [{ yAxis: 70, name: "70% Cell EOL" }], lineStyle: { color: "#B45309", type: "dashed" } },
                },
              ],
            }}
          />
          <div className="flex justify-end">
            <Link href="/bess" className="rounded bg-[#0047AB] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#00398A]">
              Open Full BESS Degradation &amp; LOBO RUL Workspace →
            </Link>
          </div>
        </div>
      )}

      {/* Forecast Provenance Card + Current Operating Assessment */}
      {activeCat === "PV_INVERTER" && meta?.model_id && (
        <div className="aegis-card flex flex-wrap items-center justify-between gap-3 p-3.5 text-xs">
          <div className="space-y-0.5">
            <div className="font-semibold text-[#0047AB] dark:text-[#82C8E5]">
              Forward Forecast Metadata: <span className="font-mono">{meta.model_id}</span> ({meta.model_version})
            </div>
            <div className="text-[#6D8196] dark:text-[#9EB0C2]">
              Horizon: {meta.horizon} · MAE: {fmtNum(meta.validation_metrics?.mae_pct, 2)}% · R²: {fmtNum(meta.validation_metrics?.r2, 3)} · Applicability: {meta.applicability_status}
            </div>
          </div>
          <Link href="/derating" className="rounded border border-[#0047AB]/45 px-3 py-1 font-semibold text-[#0047AB] hover:bg-[#0047AB]/10 dark:border-[#82C8E5]/45 dark:text-[#82C8E5]">
            Open Derating &amp; NOW-Split Analysis →
          </Link>
        </div>
      )}

      {assess && (
        <div className="aegis-card space-y-3 p-4 text-xs">
          <div className="flex items-center justify-between">
            <SectionHeader title="Current Operating & Evidence Assessment" subtitle="Strictly separates observed, derived, predicted, and missing information" />
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
            <div><strong className="text-[#0047AB] dark:text-[#82C8E5]">What is happening:</strong> {assess.what_is_happening}</div>
            <div><strong className="text-[#0047AB] dark:text-[#82C8E5]">Changing parameters:</strong> {assess.which_parameters_are_changing}</div>
            <div><strong className="text-[#0047AB] dark:text-[#82C8E5]">Likely mechanism:</strong> {assess.likely_mechanism}</div>
            <div><strong className="text-[#0047AB] dark:text-[#82C8E5]">Estimated impact:</strong> {assess.estimated_impact}</div>
            <div><strong className="text-[#0047AB] dark:text-[#82C8E5]">Supporting evidence:</strong> {assess.supporting_evidence}</div>
            <div><strong className="text-amber-700 dark:text-amber-300">What is NOT yet known:</strong> {assess.what_is_not_yet_known}</div>
          </div>
        </div>
      )}
    </div>
  );
}
