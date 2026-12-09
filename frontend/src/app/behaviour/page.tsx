"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { ColumnDef } from "@tanstack/react-table";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

const REGIME_COLORS: Record<string, string> = {
  "Low Irradiance / Ramp": "#6D8196",
  "Moderate Cloudy Regime": "#82C8E5",
  "High Irradiance Nominal": "#0047AB",
  "Peak Thermal Stress": "#C2593F",
};

export default function BehaviourDiscoveryPage() {
  const { datasetId } = useAegisGlobal();
  const q = useQuery({
    queryKey: ["behaviour-discovery", datasetId],
    queryFn: () => apiFetch(`/api/v1/multi-asset/behaviour-discovery?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const data = q.data || {};
  const regimes: any[] = data.regimes || [];
  const invComp: any[] = data.inverter_comparison || [];
  const tempBins: any[] = data.thermal_sensitivity_bins || [];
  const scatter: any[] = data.scatter_points || [];

  const regCols: ColumnDef<any>[] = [
    { accessorKey: "regime", header: "Operating Regime", cell: (c) => <span className="font-semibold text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "samples", header: "Daytime Rows" },
    { accessorKey: "share_pct", header: "Share (%)", cell: (c) => `${fmtNum(c.getValue() as number, 2)}%` },
    { accessorKey: "mean_irradiance_wm2", header: "Mean POA (W/m²)", cell: (c) => fmtNum(c.getValue() as number, 1) },
    { accessorKey: "mean_ambient_c", header: "Mean Ambient (°C)", cell: (c) => fmtNum(c.getValue() as number, 2) },
    { accessorKey: "mean_ac_power_kw", header: "Mean AC Power (kW)", cell: (c) => fmtNum(c.getValue() as number, 2) },
    { accessorKey: "specific_ac_kw_per_kwm2", header: "Specific AC (kW / kW·m⁻²)", cell: (c) => fmtNum(c.getValue() as number, 2) },
  ];

  const invCols: ColumnDef<any>[] = [
    { accessorKey: "inverter_id", header: "Inverter ID", cell: (c) => <span className="font-semibold text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "daytime_rows", header: "Daytime Rows" },
    { accessorKey: "mean_ac_power_kw", header: "Mean AC (kW)", cell: (c) => fmtNum(c.getValue() as number, 3) },
    { accessorKey: "p95_ac_power_kw", header: "P95 AC (kW)", cell: (c) => fmtNum(c.getValue() as number, 3) },
    { accessorKey: "median_delta_vs_fleet_kw", header: "Median Delta vs Fleet (kW)", cell: (c) => fmtNum(c.getValue() as number, 3) },
  ];

  if (q.isLoading) return <LoadingPanel label="Discovering operating regimes & fleet behaviour from Zenodo 17775544..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const regimeNames = regimes.map((r) => r.regime);

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Unsupervised Operating Regime & Behaviour Discovery"
        subtitle={data.method || "Daytime regime clustering, thermal sensitivity binning & peer inverter yield comparison"}
        right={
          <div className="flex items-center gap-2">
            <Badge tone="info">{data.dataset_id || "zenodo_17775544"}</Badge>
            <Badge tone="ok">{data.provenance || "MEASURED_PUBLIC"}</Badge>
          </div>
        }
      />

      <AlertBanner
        tone="info"
        title="Behaviour Discovery Guardrail"
        message={`Analyzed ${data.daytime_samples || 0} daytime MEASURED_PUBLIC intervals (POA >= 50 W/m2). Operating regimes separate meteorological ramp variability from sustained inverter-level yield deviation without mislabeling cloudy low-irradiance hours as degradation.`}
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Daytime Samples Analyzed" value={(data.daytime_samples || 0).toLocaleString()} foot="POA Irradiance >= 50 W/m2" tone="info" />
        <KpiCard label="Discovered Operating Regimes" value={regimes.length} foot="KMeans standardized 4-feature space" tone="ok" />
        <KpiCard label="Fleet Inverters Compared" value={invComp.length} foot={invComp.map((i) => i.inverter_id).join(", ")} tone="info" />
        <KpiCard label="Peak Thermal Regime Share" value={regimes.length ? `${fmtNum(regimes[regimes.length - 1]?.share_pct, 1)}%` : "—"} foot={regimes[regimes.length - 1]?.regime || ""} tone="warn" />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="aegis-card p-4">
          <SectionHeader title="Irradiance vs AC Power Operating Regimes" subtitle="Colored by discovered physical regime across downsampled measured points" />
          <EChart
            height={320}
            option={{
              tooltip: { trigger: "item" },
              legend: { data: regimeNames, textStyle: { color: "#9EB0C2" } },
              xAxis: { type: "value", name: "POA Irradiance (W/m²)", axisLabel: { color: "#6D8196" } },
              yAxis: { type: "value", name: "AC Power (kW)", axisLabel: { color: "#82C8E5" } },
              series: regimeNames.map((rname) => ({
                name: rname,
                type: "scatter",
                symbolSize: 6,
                itemStyle: { color: REGIME_COLORS[rname] || "#0047AB", opacity: 0.8 },
                data: scatter.filter((p) => p.regime === rname).map((p) => [p.irradiance_wm2, p.ac_power_kw]),
              })),
            }}
          />
        </div>

        <div className="aegis-card p-4">
          <SectionHeader title="Ambient Temperature Sensitivity Bins" subtitle="Mean AC output across all daytime hours vs high-irradiance (>= 600 W/m²) hours" />
          <EChart
            height={320}
            option={{
              tooltip: { trigger: "axis" },
              legend: { data: ["All Daytime Mean (kW)", "High Irradiance >=600 Mean (kW)"], textStyle: { color: "#9EB0C2" } },
              xAxis: { type: "category", data: tempBins.map((t) => t.temp_bin), axisLabel: { color: "#6D8196" } },
              yAxis: { type: "value", name: "Mean AC Power (kW)", axisLabel: { color: "#82C8E5" } },
              series: [
                { name: "All Daytime Mean (kW)", type: "bar", data: tempBins.map((t) => t.mean_ac_kw_all), itemStyle: { color: "#6D8196" } },
                { name: "High Irradiance >=600 Mean (kW)", type: "bar", data: tempBins.map((t) => t.mean_ac_kw_high_irr ?? 0), itemStyle: { color: "#0047AB" } },
              ],
            }}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="aegis-card p-4">
          <SectionHeader title="Discovered Operating Regimes" subtitle="Meteorological & electrical summary per KMeans cluster" />
          <DataTable data={regimes} columns={regCols} pageSize={8} />
        </div>
        <div className="aegis-card p-4">
          <SectionHeader title="Inverter Peer Comparison" subtitle="Daytime AC yield and fleet median offset across INV-1, INV-2, INV-3" />
          <DataTable data={invComp} columns={invCols} pageSize={8} />
        </div>
      </div>
    </div>
  );
}

