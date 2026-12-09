"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

export default function SensorReliabilityPage() {
  const { datasetId, assetId } = useAegisGlobal();
  const q = useQuery({
    queryKey: ["sensor-rel", datasetId, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/analytics/data-quality?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
  });

  if (q.isLoading) return <LoadingPanel label="Computing MAD spike counts, stuck sensors & CUSUM/EWMA quality Q_t..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data || {};
  const missingness: any[] = d.missingness || [];
  const dqEvents: any[] = d.data_quality_events || [];
  const sigStats: any[] = d.signal_statistics || [];

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Sensor Reliability Diagnostics · ${datasetId}`}
        subtitle="Agent 2 screening: robust MAD z-scores, stuck-sensor flatlines, timestamp consistency & quality Q_t"
        right={<ProvenanceBadge provenance={datasetId === "synthetic_pv_benchmark" ? "SIMULATED" : "MEASURED"} />}
      />

      <AlertBanner
        tone="info"
        title="Sensor Anomaly != Asset Degradation"
        message="Agent 2 screens measurement integrity (spikes, dropouts, flatlines, drift) before CPDU or any engineering model is permitted to evaluate degradation."
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Total Rows Screened" value={fmtNum(d.row_count, 0)} foot="Active filter window" tone="info" />
        <KpiCard label="Quality Events Logged" value={dqEvents.length} foot="MAD spikes / stuck / dropouts" tone={dqEvents.length > 0 ? "warn" : "ok"} />
        <KpiCard label="Monitored Channels" value={missingness.length} foot="Schema-verified signals" tone="ok" />
        <KpiCard label="CPDU Quality Floor" value="Q_t >= 0.70" foot="Blocks degraded updates below threshold" tone="info" />
      </div>

      {missingness.length > 0 && (
        <EChart
          title="Per-Signal Missingness Ratio (%)"
          provenance="DERIVED"
          height={280}
          option={{
            xAxis: { type: "category", data: missingness.map((m) => m.signal), axisLabel: { rotate: 20, fontSize: 10 } },
            yAxis: { type: "value", name: "Missing (%)" },
            series: [{ name: "Missing %", type: "bar", itemStyle: { color: "#0047AB" }, data: missingness.map((m) => m.missing_pct) }],
          }}
        />
      )}

      <SectionHeader title="Persisted Data & Sensor Quality Events" />
      <DataTable
        data={dqEvents}
        pageSize={10}
        exportName={`aegis_sensor_quality_events_${datasetId}`}
        columns={[
          { accessorKey: "event_type", header: "Detection Type", cell: (c) => <Badge tone="warn">{String(c.getValue())}</Badge> },
          { accessorKey: "signal_name", header: "Signal", cell: (c) => <span className="font-mono font-bold text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "severity", header: "Severity" },
          { accessorKey: "affected_count", header: "Samples" },
          { accessorKey: "description", header: "Diagnostic Summary" },
        ]}
      />

      {sigStats.length > 0 && (
        <>
          <SectionHeader title="Signal Statistical Plausibility & Envelope" />
          <DataTable
            data={sigStats}
            pageSize={10}
            columns={[
              { accessorKey: "signal", header: "Signal" },
              { accessorKey: "min", header: "Min", cell: (c) => fmtNum(c.getValue() as number, 2) },
              { accessorKey: "median", header: "Median", cell: (c) => fmtNum(c.getValue() as number, 2) },
              { accessorKey: "max", header: "Max", cell: (c) => fmtNum(c.getValue() as number, 2) },
              { accessorKey: "std", header: "Std Dev", cell: (c) => fmtNum(c.getValue() as number, 2) },
            ]}
          />
        </>
      )}
    </div>
  );
}

