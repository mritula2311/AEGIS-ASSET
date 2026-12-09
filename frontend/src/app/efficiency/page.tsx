"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import {
  BoxplotChart,
  ScatterRegressionChart,
  StatisticalBandChart,
  StatMetaStrip,
} from "@/components/charts/AnalyticsHelpers";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { fmtNum, provenanceTone } from "@/lib/utils";

export default function EfficiencyAnalysisPage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();
  const [effTab, setEffTab] = useState<"overview" | "statistical">("overview");
  const [resolution, setResolution] = useState<"hourly" | "daily" | "weekly" | "monthly">("daily");

  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["efficiency-ws", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/efficiency?${qs.toString()}`),
  });

  const hubQs = new URLSearchParams(qs);
  hubQs.set("resolution", resolution);
  const hubQ = useQuery({
    queryKey: ["eff-hub", datasetId, assetId, dateStart, dateEnd, resolution],
    queryFn: () => apiFetch(`/api/v1/v4/analytics-hub?${hubQs.toString()}`),
  });

  const simFallbackQ = useQuery({
    queryKey: ["eff-sim-fallback"],
    queryFn: () => apiFetch("/api/v1/analytics/efficiency?dataset_id=synthetic_pv_benchmark"),
    enabled: datasetId !== "synthetic_pv_benchmark",
  });

  const simHubQ = useQuery({
    queryKey: ["eff-sim-hub", resolution],
    queryFn: () => apiFetch(`/api/v1/v4/analytics-hub?dataset_id=synthetic_pv_benchmark&resolution=${resolution}`),
    enabled: datasetId !== "synthetic_pv_benchmark",
  });

  if (q.isLoading) return <LoadingPanel label="Analyzing DC-to-AC conversion efficiency..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const eff = d.efficiency || {};
  const simFb = simFallbackQ.data?.efficiency || {};
  const activeEff = eff.supported ? eff : (eff.simulated_preview || (simFb.supported ? simFb : {}));
  const isSimulated = !eff.supported && Boolean(activeEff.timeseries?.length);
  const ts: any[] = activeEff.timeseries || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));
  const provBadge = eff.supported ? eff.status : isSimulated ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : "NOT AVAILABLE — REQUIRED INPUT NOT PRESENT";
  const activeHubEff = hubQ.data?.efficiency?.supported ? hubQ.data.efficiency : simHubQ.data?.efficiency;

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Conversion Efficiency Analysis · ${d.selected_inverter}`}
        subtitle="Formula: Efficiency (%) = (AC Output Power / DC Input Power) × 100 · Requires valid DC and AC measurements"
        right={<Badge tone={provenanceTone(d.provenance)}>{d.provenance}</Badge>}
      />

      {!eff.supported ? (
        <AlertBanner
          tone="crit"
          title="MEASURED CONVERSION EFFICIENCY WITHHELD — Required DC Input Telemetry Absent"
          message={`${eff.reason} Measured KPIs remain strictly unavailable; an isolated SIMULATED preview from synthetic_pv_benchmark is displayed below for efficiency pipeline verification.`}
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
              subtitle="Formula: η = (P_AC / P_DC) × 100 [%] · Reference = median efficiency across daytime non-derated intervals"
              footerNote="Evaluated strictly where P_DC > 1.0 kW; never estimates conversion efficiency from POA irradiance."
              provenance={provBadge}
              height={300}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: timestamps, name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                yAxis: { type: "value", name: "Efficiency (%)", min: 82, max: 100 },
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "Efficiency (%)", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 2 }, data: ts.map((r) => r.efficiency_pct) },
                  { name: "Baseline (%)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", type: "dashed", width: 2 }, data: ts.map((r) => r.reference_efficiency_pct) },
                ],
              }}
            />

            <EChart
              title="Efficiency by AC Output Load Band"
              subtitle="Reveals expected inverter part-load droop below ~20% rated load vs flat mid-load efficiency plateau"
              footerNote="Lower part-load efficiency at dawn/dusk is normal semiconductor switching/magnetizing physics, NOT permanent damage."
              provenance={provBadge}
              height={300}
              option={{
                xAxis: { type: "category", data: (activeEff.vs_load || []).map((r: any) => r.bin), axisLabel: { rotate: 15, fontSize: 10 }, name: "AC Output Load Band", nameLocation: "middle", nameGap: 30 },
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
              subtitle="Pairs valid conversion efficiency observations against meteorological ambient boundary temperature"
              footerNote="High-ambient thermal droop can reflect core/switch heating without irreversible degradation."
              provenance={provBadge}
              height={285}
              option={{
                tooltip: { trigger: "item" },
                grid: { left: 56, right: 24, top: 38, bottom: 48, containLabel: true },
                xAxis: { type: "value", name: "Ambient Temp (°C)", nameLocation: "middle", nameGap: 26 },
                yAxis: { type: "value", name: "Eff (%)", min: 85, max: 100 },
                series: [{ name: "Ambient vs Eff", type: "scatter", symbolSize: 5, itemStyle: { color: "#0047AB" }, data: (activeEff.vs_ambient || []).map((r: any) => [r.ambient_temp_c, r.efficiency_pct]) }],
              }}
            />

            <EChart
              title="Efficiency vs IGBT Junction Temperature (°C)"
              subtitle="Maps converter conversion efficiency against semiconductor junction temperature"
              footerNote="Rising on-state resistance R_DS(on)/V_CE(sat) with Tj slightly increases conduction loss at heavy current."
              provenance={provBadge}
              height={285}
              option={{
                tooltip: { trigger: "item" },
                grid: { left: 56, right: 24, top: 38, bottom: 48, containLabel: true },
                xAxis: { type: "value", name: "IGBT Junction Temp Tj (°C)", nameLocation: "middle", nameGap: 26 },
                yAxis: { type: "value", name: "Eff (%)", min: 85, max: 100 },
                series: [{ name: "Tj vs Eff", type: "scatter", symbolSize: 5, itemStyle: { color: "#D97706" }, data: (activeEff.vs_tj || []).map((r: any) => [r.junction_temp_c, r.efficiency_pct]) }],
              }}
            />

            <EChart
              title="Total DC-to-AC Conversion Losses (P_DC - P_AC kW) Over Time"
              subtitle="Direct boundary dissipation P_loss = P_DC - P_AC [kW] Driving Thermal Stress"
              footerNote="Represents total converter switching + conduction + inductor/filter losses (not standalone IGBT junction loss)."
              provenance={provBadge}
              height={295}
              option={{
                legend: { top: 2 },
                xAxis: { type: "category", data: timestamps, name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                yAxis: { type: "value", name: "Total Losses (kW)" },
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "Conversion Loss P_dc - P_ac (kW)", type: "line", showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C", width: 2 }, areaStyle: { opacity: 0.14, color: "#B91C1C" }, data: ts.map((r) => r.losses_kw) },
                ],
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

          {/* Section 6 Expanded Multi-Resolution Statistical Efficiency & Relationships */}
          <div className="aegis-card flex flex-wrap items-center justify-between gap-3 p-3 text-xs">
            <div className="flex flex-wrap gap-1.5" role="tablist">
              <button
                type="button"
                role="tab"
                aria-selected={effTab === "overview"}
                onClick={() => setEffTab("overview")}
                className={effTab === "overview" ? "rounded bg-[#0047AB] px-3 py-1.5 font-semibold text-white" : "rounded border border-[#6D8196]/40 px-3 py-1.5 font-medium text-slate-700 dark:text-[#CBD5E1]"}
              >
                Overview Complete (4 Preserved Charts Above)
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={effTab === "statistical"}
                onClick={() => setEffTab("statistical")}
                className={effTab === "statistical" ? "rounded bg-[#0047AB] px-3 py-1.5 font-semibold text-white" : "rounded border border-[#6D8196]/40 px-3 py-1.5 font-medium text-slate-700 dark:text-[#CBD5E1]"}
              >
                Daily/Weekly Mean, Median, IQR/MAD & Operating Scatters
              </button>
            </div>
            <label className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
              Resolution:{" "}
              <select
                value={resolution}
                onChange={(e) => setResolution(e.target.value as any)}
                aria-label="Efficiency Aggregation Resolution"
                className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 text-xs font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
              >
                <option value="hourly">Hourly</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </label>
          </div>

          {effTab === "statistical" && activeHubEff?.supported && (
            <div className="space-y-4">
              <StatMetaStrip statData={activeHubEff.resolution_stats} />
              <div className="aegis-card p-3 text-[11px] text-amber-700 dark:text-amber-300">
                <strong>Engineering Caution:</strong> {activeHubEff.degradation_disclaimer}
              </div>
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <StatisticalBandChart title="Daily Efficiency Mean, Median, IQR & OLS Slope" statData={activeHubEff.daily_stats} provenance={provBadge} />
                <StatisticalBandChart title="Weekly Efficiency Mean, Median, IQR & OLS Slope" statData={activeHubEff.weekly_stats} provenance={provBadge} />
                <BoxplotChart title="Daily Efficiency Distribution Box Plot [Min, Q1, Med, Q3, Max]" statData={activeHubEff.daily_stats} provenance={provBadge} />
                <BoxplotChart title="Weekly Efficiency Distribution Box Plot" statData={activeHubEff.weekly_stats} provenance={provBadge} />
                <ScatterRegressionChart title="Efficiency vs Active AC Output Power" scatter={activeHubEff.scatters?.eff_vs_ac} provenance={provBadge} />
                <ScatterRegressionChart title="Efficiency vs Reactive Power" scatter={activeHubEff.scatters?.eff_vs_reactive} provenance={provBadge} />
                <ScatterRegressionChart title="Efficiency vs Ambient Temp" scatter={activeHubEff.scatters?.eff_vs_ambient} provenance={provBadge} />
                <ScatterRegressionChart title="Efficiency vs IGBT Temp Rise (ΔT_IGBT)" scatter={activeHubEff.scatters?.eff_vs_delta_t} provenance={provBadge} />
              </div>
            </div>
          )}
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
