"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { fmtNum } from "@/lib/utils";
import { EChart } from "@/components/charts/EChart";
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
  const kpis: any[] = v4Q.data?.kpis || [];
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
  const tjLimit: number | null = legacyCharts.tj_limit_c ?? null;
  const hasThermalTj = engTs.some((r) => r.junction_temp_c != null);
  const pvoTrace: any[] = legacyCharts.predicted_vs_observed_derating || [];
  const txSeries: any[] = txQ.data?.telemetry_series || [];
  const bessSeries: any[] = bessQ.data?.cycle_series || [];

  return (
    <div className="space-y-5">
      {/* Dynamic Asset Profile Banner */}
      <SectionHeader
        title={`Asset Health Overview · ${profile.asset_name || profile.asset_id} (${activeCat})`}
        subtitle={`Dataset: ${profile.dataset_id} · Site: ${profile.site_name} ${profile.site_coordinates_verified ? "(Verified Coords)" : "(Coords Unavailable — Not Fabricated)"} · Module Status: ${profile.module_status}`}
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

      {/* Asset-Specific Engineering Graphs */}
      {activeCat === "PV_INVERTER" && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <EChart
            title="PV Output Power & Horizon Forecast (Historical <= NOW | Forecast > NOW)"
            provenance={pvFcQ.data?.historical_provenance || "MEASURED"}
            height={310}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: allTimes },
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
            provenance="DERIVED"
            height={310}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: allTimes },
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
            provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "DERIVED"}
            height={300}
            option={{
              legend: { top: 2 },
              xAxis: { type: "category", data: engTs.map((r) => String(r.timestamp).slice(0, 16)) },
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
            provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "MEASURED"}
            height={300}
            option={{
              tooltip: { trigger: "item" },
              legend: { top: 2 },
              xAxis: { type: "value", name: "POA Irradiance (W/m²)" },
              yAxis: { type: "value", name: "Actual AC Power (kW)" },
              series: [
                {
                  name: "Measured Operating Points",
                  type: "scatter",
                  symbolSize: 5,
                  itemStyle: { color: "#0047AB", opacity: 0.65 },
                  data: irrRel.map((r) => [r.irradiance_wm2, r.ac_power_kw]),
                },
                {
                  name: "Expected Baseline (kW)",
                  type: "scatter",
                  symbolSize: 4,
                  itemStyle: { color: "#D97706", opacity: 0.7 },
                  data: irrRel.map((r) => [r.irradiance_wm2, r.expected_ac_kw]),
                },
              ],
            }}
          />

          <EChart
            title="Derating Severity & Episode Energy Loss Timeline"
            provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "DERIVED"}
            height={300}
            option={{
              legend: { top: 2 },
              xAxis: { type: "category", data: derTimeline.map((e) => String(e.start).slice(5, 16)) },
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
            provenance="DERIVED"
            height={300}
            option={{
              legend: { top: 2 },
              xAxis: { type: "value", name: "|Correlation| with Derating" },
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
          <EChart
            title={
              hasThermalTj
                ? "IGBT Junction, Heatsink & Ambient Temp vs Time (with Thermal Limit)"
                : "Ambient Boundary Temp vs Time (IGBT Tj & Heatsink WITHHELD — Sensors Absent)"
            }
            provenance={hasThermalTj ? (pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "MEASURED") : "MEASURED"}
            height={300}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: engTs.map((r) => String(r.timestamp).slice(0, 16)) },
              yAxis: { type: "value", name: "Temp (°C)" },
              dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
              series: [
                ...(hasThermalTj
                  ? [
                      {
                        name: "IGBT Junction Tj (°C)",
                        type: "line" as const,
                        showSymbol: false,
                        itemStyle: { color: "#B91C1C" },
                        lineStyle: { color: "#B91C1C", width: 2 },
                        data: engTs.map((r) => r.junction_temp_c),
                        markLine:
                          tjLimit != null
                            ? {
                                silent: true,
                                label: { formatter: `Tj_max ${tjLimit}°C`, color: "#B91C1C" },
                                lineStyle: { color: "#B91C1C", type: "dashed" as const, width: 1.8 },
                                data: [{ yAxis: tjLimit }],
                              }
                            : undefined,
                      },
                      {
                        name: "Heatsink Th (°C)",
                        type: "line" as const,
                        showSymbol: false,
                        itemStyle: { color: "#D97706" },
                        lineStyle: { color: "#D97706", width: 1.8 },
                        data: engTs.map((r) => r.heatsink_temp_c),
                      },
                    ]
                  : []),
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

          {/* Chart 5 (Executive Overview #5): Conversion Efficiency Over Time */}
          {effSupported && effTs.length > 0 ? (
            <EChart
              title="Conversion Efficiency Over Time (%)"
              provenance={pvLegacyQ.data?.provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "DERIVED"}
              height={300}
              option={{
                legend: { top: 2 },
                xAxis: { type: "category", data: effTs.map((r) => String(r.timestamp).slice(0, 16)) },
                yAxis: { type: "value", name: "Efficiency (%)", min: 82, max: 100 },
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  {
                    name: "Conversion Efficiency (%)",
                    type: "line",
                    showSymbol: false,
                    itemStyle: { color: "#0F766E" },
                    lineStyle: { color: "#0F766E", width: 2 },
                    data: effTs.map((r) => r.efficiency_pct),
                  },
                  {
                    name: "Reference Baseline (%)",
                    type: "line",
                    showSymbol: false,
                    itemStyle: { color: "#0047AB" },
                    lineStyle: { color: "#0047AB", type: "dashed", width: 1.8 },
                    data: effTs.map((r) => r.reference_efficiency_pct),
                  },
                ],
              }}
            />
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
                provenance="PREDICTED"
                height={310}
                option={{
                  legend: { top: 2, type: "scroll" },
                  xAxis: { type: "category", data: pvoTrace.map((r) => String(r.timestamp).slice(0, 16)) },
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
