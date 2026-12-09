"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

const REGIME_COLORS: Record<string, string> = {
  "Low Irradiance / Ramp": "#6D8196",
  "Moderate Cloudy Regime": "#82C8E5",
  "High Irradiance Nominal": "#0047AB",
  "Peak Thermal Stress": "#B91C1C",
};

export default function FaultAndAnomalyAnalysisPage() {
  const { datasetId, assetId } = useAegisGlobal();

  const behQ = useQuery({
    queryKey: ["beh-fault", datasetId],
    queryFn: () => apiFetch(`/api/v1/multi-asset/behaviour-discovery?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const alQ = useQuery({
    queryKey: ["alerts-fault", datasetId, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/alerts?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
  });

  if (behQ.isLoading || alQ.isLoading) return <LoadingPanel label="Analyzing operating regimes, contextual residuals & active alerts..." />;
  if (behQ.error) return <ErrorPanel error={behQ.error} />;

  const beh = behQ.data || {};
  const regimes: any[] = beh.regimes || [];
  const scatter: any[] = beh.scatter_points || [];
  const alerts: any[] = alQ.data?.alerts || [];

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Fault, Anomaly & Operating-Regime Analysis"
        subtitle="Separates benign meteorological operating-mode variation from persistent physical fault or degradation alerts"
        right={<ProvenanceBadge provenance={datasetId === "synthetic_pv_benchmark" ? "SIMULATED" : "MEASURED"} />}
      />

      <AlertBanner
        tone="info"
        title="Context-Conditioned Attribution Policy"
        message="Unfamiliar or transient regimes (low irradiance, cloud ramps) trigger regime clustering rather than permanent degradation alarms unless corroborated across comparable windows and CPDU quality gates."
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Discovered Operating Regimes" value={regimes.length} foot={beh.method || "KMeans k=4"} tone="info" />
        <KpiCard label="Daytime Samples Evaluated" value={fmtNum(beh.daytime_samples, 0)} foot="Comparable irradiance >= 50 W/m2" tone="ok" />
        <KpiCard label="Active Engineering Alerts" value={alerts.filter((a) => a.lifecycle === "ACTIVE").length} foot={`${alerts.length} total raised`} tone={alerts.some((a) => a.lifecycle === "ACTIVE") ? "warn" : "ok"} />
        <KpiCard label="Peer Inverters Compared" value={(beh.inverter_comparison || []).length} foot="Fleet cross-comparison" tone="info" />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <EChart
          title="Daytime Operating Regimes (Irradiance vs AC Power)"
          provenance="DERIVED"
          height={310}
          option={{
            legend: { data: regimes.map((r) => r.regime), top: 4 },
            xAxis: { type: "value", name: "Irradiance (W/m²)" },
            yAxis: { type: "value", name: "AC Power (kW)" },
            series: regimes.map((r) => ({
              name: r.regime,
              type: "scatter",
              symbolSize: 6,
              itemStyle: { color: REGIME_COLORS[r.regime] || "#0047AB", opacity: 0.8 },
              data: scatter.filter((p) => p.regime === r.regime).map((p) => [p.irradiance_wm2, p.ac_power_kw]),
            })),
          }}
        />

        <div className="aegis-card p-4">
          <SectionHeader title="Regime Breakdown" />
          <DataTable
            data={regimes}
            pageSize={6}
            columns={[
              { accessorKey: "regime", header: "Regime" },
              { accessorKey: "share_pct", header: "Share (%)", cell: (c) => `${fmtNum(c.getValue() as number, 1)}%` },
              { accessorKey: "mean_irradiance_wm2", header: "Mean POA (W/m²)" },
              { accessorKey: "mean_ac_power_kw", header: "Mean AC (kW)" },
            ]}
          />
        </div>
      </div>

      <SectionHeader title="Anomaly & Engineering Alert Queue" />
      <DataTable
        data={alerts}
        pageSize={10}
        exportName={`aegis_fault_alerts_${datasetId}`}
        columns={[
          { accessorKey: "category", header: "Category", cell: (c) => <Badge tone="warn">{String(c.getValue())}</Badge> },
          { accessorKey: "severity", header: "Severity" },
          { accessorKey: "lifecycle", header: "Lifecycle" },
          { accessorKey: "title", header: "Finding" },
          { accessorKey: "recommended_action", header: "Recommended Engineer Action" },
        ]}
      />
    </div>
  );
}

