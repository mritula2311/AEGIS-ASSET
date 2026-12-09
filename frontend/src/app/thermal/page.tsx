"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import {
  BoxplotChart,
  ScatterRegressionChart,
  StatisticalBandChart,
  StatMetaStrip,
} from "@/components/charts/AnalyticsHelpers";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";
import { Sliders } from "lucide-react";

type ThermalTab = "overview" | "relationships" | "trends";

export default function ThermalIntelligencePage() {
  const { datasetId, assetId, dateStart, dateEnd, openImpactingDrawer } = useAegisGlobal();
  const [activeTab, setActiveTab] = useState<ThermalTab>("overview");
  const [resolution, setResolution] = useState<"hourly" | "daily" | "weekly" | "monthly">("daily");

  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["thermal", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/thermal?${qs.toString()}`),
  });

  const hubQs = new URLSearchParams(qs);
  hubQs.set("resolution", resolution);
  const hubQ = useQuery({
    queryKey: ["thermal-hub", datasetId, assetId, dateStart, dateEnd, resolution],
    queryFn: () => apiFetch(`/api/v1/v4/analytics-hub?${hubQs.toString()}`),
  });

  const simThQ = useQuery({
    queryKey: ["thermal-sim-fallback"],
    queryFn: () => apiFetch("/api/v1/analytics/thermal?dataset_id=synthetic_pv_benchmark"),
    enabled: datasetId !== "synthetic_pv_benchmark",
  });

  const simHubQ = useQuery({
    queryKey: ["thermal-sim-hub", resolution],
    queryFn: () => apiFetch(`/api/v1/v4/analytics-hub?dataset_id=synthetic_pv_benchmark&resolution=${resolution}`),
    enabled: datasetId !== "synthetic_pv_benchmark",
  });

  if (q.isLoading) return <LoadingPanel label="Verifying thermal telemetry & RC model applicability..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const imp = d.thermal_impact || {};
  const supported = Boolean(d.junction_temp_supported);
  const simImp = simThQ.data?.thermal_impact || {};
  const activeThermalSeries: any[] = supported ? imp.series || [] : simImp.series || [];
  const ser: any[] = activeThermalSeries;
  const timestamps = ser.map((r) => String(r.timestamp || "").slice(0, 16));
  const tjLimit = supported ? imp.tj_limit_c : simImp.tj_limit_c;
  const rainCycles: any[] = supported ? d.rainflow?.cycles || [] : simThQ.data?.rainflow?.cycles || [];
  const isSynth = Boolean(imp.is_synthetic_proxy || datasetId === "synthetic_pv_benchmark");
  const isSimFallback = !supported && ser.length > 0;

  const tjRow = (imp.thermal_parameters || []).find((r: any) => r.parameter === "junction_temp_c");
  const hsRow = (imp.thermal_parameters || []).find((r: any) => r.parameter === "heatsink_temp_c");
  const ambRow = (imp.thermal_parameters || []).find((r: any) => r.parameter === "ambient_temp_c");
  const headroom = supported && tjLimit != null && tjRow?.latest_value != null ? tjLimit - tjRow.latest_value : null;
  const exTherm = supported ? hubQ.data?.thermal || {} : simHubQ.data?.thermal || {};
  const measuredThermStats = hubQ.data?.thermal?.series_stats || {};
  const thStats = exTherm.series_stats || {};
  const thScat = exTherm.scatters || {};
  const thProv = isSimFallback ? "SIMULATED PREVIEW (synthetic_pv_benchmark)" : isSynth ? "SIMULATED" : supported ? "MEASURED" : "UNKNOWN";

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Thermal Intelligence · ${d.selected_inverter || assetId}`}
        subtitle="Measured vs calculated thermal states, RC network applicability, Rainflow cycles & withheld-input protection"
        right={
          <div className="flex items-center gap-2">
            <ProvenanceBadge provenance={isSynth ? "SIMULATED" : supported ? "MEASURED" : "UNKNOWN"} />
            <button
              type="button"
              onClick={() => openImpactingDrawer("thermal")}
              className="inline-flex items-center gap-1.5 rounded bg-[#0047AB] px-3 py-1 text-xs font-bold text-white hover:bg-[#00398A]"
            >
              <Sliders className="h-3.5 w-3.5" />
              Impacting Thermal Parameters
            </button>
          </div>
        }
      />

      {!supported ? (
        <AlertBanner
          tone="crit"
          title="IGBT JUNCTION TEMPERATURE PREDICTION WITHHELD — Required Inputs Not Present"
          message="Measured heatsink temperature (heatsink_temp_c), DC/IGBT losses, and calibrated foster/Cauer thermal RC parameters (R_th, C_th) are absent in this dataset. Per AEGIS Section 8 policy, missing thermal predictions are explicitly withheld rather than displaying synthetic fallback curves."
        />
      ) : (
        <AlertBanner
          tone="warn"
          title="SYNTHETIC BENCHMARK TRACK — Not Field-Measured IGBT Temperature"
          message="These thermal time series derive from synthetic_pv_benchmark (SIMULATED provenance) for validating Backward-Euler thermal RC & ASTM E1049-85 Rainflow pipelines — NEVER present them as measured industrial IGBT validation."
        />
      )}

      {/* Thermal KPI Summary Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard
          label="Ambient Temp (MEASURED)"
          value={ambRow?.latest_value != null ? `${fmtNum(ambRow.latest_value, 2)} °C` : "UNAVAILABLE"}
          foot="Meteorological boundary"
          tone={ambRow?.latest_value != null ? "ok" : "warn"}
        />
        <KpiCard
          label={isSynth ? "Heatsink Temp (SIMULATED)" : "Heatsink Temp (MEASURED)"}
          value={hsRow?.latest_value != null ? `${fmtNum(hsRow.latest_value, 2)} °C` : "WITHHELD / ABSENT"}
          foot={hsRow?.status || "NOT_PRESENT"}
          tone={hsRow?.latest_value != null ? (isSynth ? "warn" : "ok") : "crit"}
        />
        <KpiCard
          label={isSynth ? "IGBT Tj (SIMULATED)" : "IGBT Junction Temp"}
          value={supported && tjRow?.latest_value != null ? `${fmtNum(tjRow.latest_value, 2)} °C` : "WITHHELD"}
          foot={supported ? (isSynth ? "SYNTHETIC_PROXY" : "MEASURED / RC") : "REQUIRED TELEMETRY ABSENT"}
          tone={supported ? (isSynth ? "warn" : "ok") : "crit"}
        />
        <KpiCard
          label="Thermal Headroom"
          value={headroom != null ? `${fmtNum(headroom, 2)} °C` : "UNAVAILABLE"}
          foot={tjLimit != null ? `Limit ${tjLimit} °C` : "No verified Tj_max"}
          tone={headroom != null ? (headroom < 10 ? "crit" : "ok") : "warn"}
        />
        <KpiCard
          label="Rainflow Thermal Cycles"
          value={supported ? `${rainCycles.length} cycles` : "NOT EXECUTABLE"}
          foot={supported ? "ASTM E1049-85 on valid Tj" : "Requires continuous Tj(t)"}
          tone={supported ? "info" : "warn"}
        />
      </div>

      {/* Mathematical Equations & Parameter Provenance Guard */}
      <div className="aegis-card space-y-2 p-4 text-xs">
        <div className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">Governing Thermal &amp; Fatigue Equations</div>
        <div className="font-mono text-[11px] opacity-90">
          Lumped Cauer RC ODE: C_i · dT_i/dt = P_loss,i(t) - Σ (T_i - T_j) / R_ij  [°C]  |  Steady: T_j = T_h + P_loss · (R_jc + R_ch)  [°C]
        </div>
        <div className="text-[#6D8196]">
          Eligibility requires verified semiconductor power losses (never raw P_dc - P_ac), heatsink NTC sensor, and switch datasheet R_th / C_th values.
        </div>
      </div>

      {/* Thermal Parameter Table */}
      <SectionHeader title="Thermal Parameter Provenance & Applicability" />
      <DataTable
        data={imp.thermal_parameters || []}
        pageSize={10}
        columns={[
          { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold">{String(c.getValue())}</span> },
          { accessorKey: "latest_value", header: "Value", cell: (c) => (c.getValue() != null ? fmtNum(c.getValue() as number, 3) : "WITHHELD") },
          { accessorKey: "unit", header: "Unit" },
          { accessorKey: "status", header: "Status", cell: (c) => <Badge tone={String(c.getValue()).includes("NOT AVAILABLE") ? "crit" : "warn"}>{String(c.getValue())}</Badge> },
          { accessorKey: "provenance", header: "Provenance Source", cell: (c) => <ProvenanceBadge provenance={String(c.getValue())} /> },
        ]}
      />

      {/* Missing Requirement Checklist when Withheld */}
      {!supported && (imp.data_requirements || []).length > 0 && (
        <>
          <SectionHeader title="Required Missing Inputs for Validated Thermal Execution" />
          <DataTable
            data={imp.data_requirements || []}
            pageSize={10}
            columns={[
              { accessorKey: "item", header: "Required Signal / Parameter", cell: (c) => <span className="font-semibold text-red-600 dark:text-red-400">{String(c.getValue())}</span> },
              { accessorKey: "role", header: "Physical Equation Dependency" },
              { accessorKey: "status", header: "Current Status", cell: (c) => <Badge tone="crit">{String(c.getValue())}</Badge> },
            ]}
          />
        </>
      )}

      {/* Charts rendered directly when measured/synthetic OR as clearly tagged SIMULATED PREVIEW when sensors absent */}
      {ser.length > 0 && (
        <div className="space-y-4">
          {isSimFallback && (
            <SectionHeader
              title="Simulated Thermal Preview Suite (synthetic_pv_benchmark)"
              subtitle="Displayed to prevent empty thermal screens while zenodo_17775544 omits IGBT/heatsink NTC sensors — STRICTLY tagged SIMULATED PREVIEW"
              right={<ProvenanceBadge provenance="SIMULATED" />}
            />
          )}
          <div className="aegis-card flex flex-wrap items-center justify-between gap-3 p-3 text-xs">
            <div className="flex flex-wrap gap-1.5" role="tablist">
              {[
                { id: "overview", label: "Preserved Thermal & Rainflow (2 Charts)" },
                { id: "relationships", label: "Power vs Tj / ΔT_IGBT Scatters" },
                { id: "trends", label: "Thermal IQR, MAD, Boxplots & Slopes" },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={activeTab === t.id}
                  onClick={() => setActiveTab(t.id as ThermalTab)}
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
            <label className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
              Resolution:{" "}
              <select
                value={resolution}
                onChange={(e) => setResolution(e.target.value as any)}
                aria-label="Thermal Aggregation Resolution"
                className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 text-xs font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
              >
                <option value="hourly">Hourly</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </label>
          </div>

          {activeTab === "overview" && (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
              <EChart
                title="IGBT Junction, Heatsink & Ambient Temperatures (°C)"
                subtitle={`Thermal boundary channels${tjLimit != null ? ` · Threshold limit Tj_max = ${tjLimit} °C` : ""}`}
                footerNote="Synthetic proxy thermal ODE signals evaluate Foster/Cauer & Rainflow code paths; never presented as measured field IGBT validation."
                provenance={thProv}
                height={310}
                option={{
                  legend: { top: 4 },
                  xAxis: { type: "category", data: timestamps, name: "UTC Timestamp", nameLocation: "middle", nameGap: 26 },
                  yAxis: { type: "value", name: "Temperature (°C)" },
                  dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                  series: [
                    {
                      name: "Junction Tj (°C)",
                      type: "line",
                      showSymbol: false,
                      lineStyle: { color: "#B91C1C", width: 2.2, type: isSynth ? "dotted" : "solid" },
                      data: ser.map((r) => r.junction_temp_c),
                      markLine: tjLimit != null ? { silent: true, label: { formatter: `Tj_max ${tjLimit}°C`, color: "#B91C1C" }, lineStyle: { color: "#B91C1C", type: "dashed", width: 1.6 }, data: [{ yAxis: tjLimit }] } : undefined,
                    },
                    { name: "Heatsink Th (°C)", type: "line", showSymbol: false, lineStyle: { color: "#B45309", width: 1.8, type: isSynth ? "dotted" : "solid" }, data: ser.map((r) => r.heatsink_temp_c) },
                    { name: "Ambient Ta (°C)", type: "line", showSymbol: false, lineStyle: { color: "#0047AB", width: 1.6 }, data: ser.map((r) => r.ambient_temp_c) },
                  ],
                }}
              />

              <EChart
                title="Thermal Swing Distribution (ASTM E1049-85 Rainflow Cycles)"
                subtitle={`Extracted ${rainCycles.length} closed thermal hysteresis cycles (showing first 60)`}
                footerNote="Miner linear cumulative fatigue D(t) remains blocked unless device-specific OEM Bayerer curve coefficients are explicitly registered."
                provenance={thProv}
                height={310}
                option={{
                  xAxis: { type: "category", data: rainCycles.slice(0, 60).map((_, i) => `C${i + 1}`), name: "Thermal Cycle Index", nameLocation: "middle", nameGap: 26 },
                  yAxis: { type: "value", name: "Cycle Swing ΔTj (K)" },
                  series: [
                    { name: "Cycle Amplitude ΔTj (K)", type: "bar", itemStyle: { color: "#0047AB" }, data: rainCycles.slice(0, 60).map((r) => r.range_delta_t) },
                  ],
                }}
              />
            </div>
          )}

          {activeTab === "relationships" && (
            <div className="space-y-4">
              <div className="aegis-card p-3 text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                <strong>Equations:</strong> {exTherm.equations?.delta_t_igbt} · {exTherm.equations?.delta_t_jc} · {exTherm.equations?.delta_t_ha} ·{" "}
                <span className="text-amber-700 dark:text-amber-300">{exTherm.equations?.rth_note}</span>
              </div>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
                <ScatterRegressionChart title="Active Power vs IGBT Junction Temp (Tj)" scatter={thScat.ac_vs_tj} provenance={thProv} />
                <ScatterRegressionChart title="Active Power vs Temp Rise ΔT_IGBT (Tj - Tair)" scatter={thScat.ac_vs_delta_t_igbt} provenance={thProv} />
                <ScatterRegressionChart title="IGBT Junction Temp vs Ambient Temp" scatter={thScat.tj_vs_ambient} provenance={thProv} />
                <ScatterRegressionChart title="Heatsink Temp vs IGBT Junction Temp" scatter={thScat.heatsink_vs_tj} provenance={thProv} />
                <ScatterRegressionChart title="Thermal Headroom vs Active Power" scatter={thScat.headroom_vs_ac} provenance={thProv} />
                <ScatterRegressionChart title="Reactive Power vs ΔT_IGBT" scatter={thScat.reactive_vs_delta_t} provenance={thProv} />
              </div>
            </div>
          )}

          {activeTab === "trends" && (
            <div className="space-y-4">
              <StatMetaStrip statData={thStats.delta_t_igbt_c || thStats.junction_temp_c} />
              <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                <StatisticalBandChart title={`IGBT Junction Temp (${resolution}) Mean, Median, IQR & OLS`} statData={thStats.junction_temp_c} provenance={thProv} />
                <StatisticalBandChart title={`IGBT Temp Rise ΔT_IGBT = Tj - Tair (${resolution})`} statData={thStats.delta_t_igbt_c} provenance={thProv} />
                <StatisticalBandChart title={`Thermal Headroom (${resolution}) Mean, Median, IQR & OLS`} statData={thStats.thermal_headroom_c} provenance={thProv} />
                <BoxplotChart title={`ΔT_IGBT (${resolution}) Distribution Box Plot`} statData={thStats.delta_t_igbt_c} provenance={thProv} />
                <StatisticalBandChart title={`Junction-to-Heatsink ΔT_jc (${resolution})`} statData={thStats.delta_t_jc_c} provenance={thProv} />
                <StatisticalBandChart title={`Heatsink-to-Ambient ΔT_ha (${resolution})`} statData={thStats.delta_t_ha_c} provenance={thProv} />
              </div>
            </div>
          )}
        </div>
      )}

      {!supported && measuredThermStats.ambient_temp_c?.supported && (
        <div className="space-y-4">
          <SectionHeader title="Measured Ambient Meteorological Boundary Statistics (Available Even While IGBT Tj is Withheld)" />
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <StatisticalBandChart title="Ambient Temp Boundary (Daily Mean, Median, IQR & OLS)" statData={measuredThermStats.ambient_temp_c} provenance="MEASURED" />
            <BoxplotChart title="Ambient Temp Box Plot [Min, Q1, Median, Q3, Max]" statData={measuredThermStats.ambient_temp_c} provenance="MEASURED" />
          </div>
        </div>
      )}
    </div>
  );
}
