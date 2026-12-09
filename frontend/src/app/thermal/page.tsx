"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";
import { Sliders } from "lucide-react";

export default function ThermalIntelligencePage() {
  const { datasetId, assetId, dateStart, dateEnd, openImpactingDrawer } = useAegisGlobal();
  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["thermal", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/thermal?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel label="Verifying thermal telemetry & RC model applicability..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const imp = d.thermal_impact || {};
  const supported = Boolean(d.junction_temp_supported);
  const ser: any[] = supported ? imp.series || [] : [];
  const timestamps = ser.map((r) => String(r.timestamp || "").slice(0, 16));
  const tjLimit = supported ? imp.tj_limit_c : null;
  const rainCycles: any[] = supported ? d.rainflow?.cycles || [] : [];
  const isSynth = Boolean(imp.is_synthetic_proxy || datasetId === "synthetic_pv_benchmark");

  const tjRow = (imp.thermal_parameters || []).find((r: any) => r.parameter === "junction_temp_c");
  const hsRow = (imp.thermal_parameters || []).find((r: any) => r.parameter === "heatsink_temp_c");
  const ambRow = (imp.thermal_parameters || []).find((r: any) => r.parameter === "ambient_temp_c");
  const headroom = supported && tjLimit != null && tjRow?.latest_value != null ? tjLimit - tjRow.latest_value : null;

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

      {/* Charts ONLY rendered when synthetic/measured thermal channels genuinely exist */}
      {supported && ser.length > 0 && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <EChart
            title="IGBT Junction, Heatsink & Ambient Temperatures (°C)"
            provenance={isSynth ? "SIMULATED" : "MEASURED"}
            height={310}
            option={{
              legend: { top: 4 },
              xAxis: { type: "category", data: timestamps },
              yAxis: { type: "value", name: "°C" },
              dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
              series: [
                { name: "Junction Tj (°C)", type: "line", showSymbol: false, lineStyle: { color: "#B91C1C", width: 2.2, type: isSynth ? "dotted" : "solid" }, data: ser.map((r) => r.junction_temp_c) },
                { name: "Heatsink Th (°C)", type: "line", showSymbol: false, lineStyle: { color: "#B45309", width: 1.8, type: isSynth ? "dotted" : "solid" }, data: ser.map((r) => r.heatsink_temp_c) },
                { name: "Ambient Ta (°C)", type: "line", showSymbol: false, lineStyle: { color: "#0047AB", width: 1.6 }, data: ser.map((r) => r.ambient_temp_c) },
              ],
            }}
          />

          <EChart
            title="Thermal Swing Distribution (ASTM E1049-85 Rainflow Cycles)"
            provenance={isSynth ? "SIMULATED" : "DERIVED"}
            height={310}
            option={{
              xAxis: { type: "category", data: rainCycles.slice(0, 60).map((_, i) => `C${i + 1}`), name: "Cycle" },
              yAxis: { type: "value", name: "ΔTj (K)" },
              series: [
                { name: "Cycle Amplitude ΔTj (K)", type: "bar", itemStyle: { color: "#0047AB" }, data: rainCycles.slice(0, 60).map((r) => r.range_delta_t) },
              ],
            }}
          />
        </div>
      )}
    </div>
  );
}
