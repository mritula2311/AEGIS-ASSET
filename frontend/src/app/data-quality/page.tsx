"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Edge, Node } from "@xyflow/react";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { FlowDiagram } from "@/components/diagrams/FlowDiagram";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { provenanceTone } from "@/lib/utils";

const PIPELINE_STEPS = [
  "Raw Ingestion",
  "Schema Validation",
  "Unit Normalization",
  "Timestamp Alignment",
  "Missingness Analysis",
  "Outlier Detection",
  "Sensor Reliability (Q_t)",
  "Operating Context",
  "Quality Gate Approval",
];

const PIPELINE_NODES: Node[] = PIPELINE_STEPS.map((label, i) => ({
  id: `dq_${i}`,
  position: { x: (i % 5) * 210, y: Math.floor(i / 5) * 110 },
  data: { label: `${i + 1}. ${label}` },
  style: { background: "#111C2E", color: "#E5E7EB", border: "1px solid #0047AB", borderRadius: 8, fontSize: 11, width: 185 },
}));

const PIPELINE_EDGES: Edge[] = PIPELINE_STEPS.slice(0, -1).map((_, i) => ({
  id: `e_${i}`,
  source: `dq_${i}`,
  target: `dq_${i + 1}`,
  animated: true,
  style: { stroke: "#82C8E5" },
}));

export default function DataQualityPage() {
  const { datasetId, assetId } = useAegisGlobal();
  const [focusSig, setFocusSig] = useState("");

  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (focusSig) qs.set("signal_name", focusSig);

  const q = useQuery({
    queryKey: ["dq-centre", datasetId, assetId, focusSig],
    queryFn: () => apiFetch(`/api/v1/analytics/data-quality?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const d = q.data;
  const trace: any[] = d.channel_trace || [];
  const hm: any[] = d.missingness_heatmap || [];
  const hmAssets = Array.from(new Set(hm.map((r) => r.asset)));
  const hmSigs = Array.from(new Set(hm.map((r) => r.signal)));

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Data & Sensor Quality Centre"
        subtitle={`Canonical ingestion checks, missingness heatmaps, CUSUM/EWMA sensor drift & signal reconstruction for ${datasetId}`}
        right={
          <div className="flex items-center gap-2 text-xs">
            <span>Inspect Signal:</span>
            <select
              value={focusSig || d.drift_summary?.signal || ""}
              onChange={(e) => setFocusSig(e.target.value)}
              className="rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1"
            >
              {(d.signals || []).map((s: any) => (
                <option key={s.signal_name} value={s.signal_name}>
                  {s.signal_name}
                </option>
              ))}
            </select>
          </div>
        }
      />

      <FlowDiagram nodes={PIPELINE_NODES} edges={PIPELINE_EDGES} height={240} />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <EChart
          title="Asset × Signal Missingness Heatmap (%)"
          provenance="DERIVED_FROM_MEASURED"
          height={300}
          option={{
            xAxis: { type: "category", data: hmSigs, axisLabel: { rotate: 20, fontSize: 10 } },
            yAxis: { type: "category", data: hmAssets },
            visualMap: { min: 0, max: 20, orient: "horizontal", left: "center", bottom: 0 },
            series: [{ type: "heatmap", label: { show: true }, data: hm.map((r) => [r.signal, r.asset, r.missing_pct]) }],
          }}
        />
        <EChart
          title={`Channel Reconstruction & CUSUM Drift (${d.drift_summary?.signal || "signal"})`}
          provenance="DERIVED_FROM_MEASURED"
          height={300}
          option={{
            legend: { top: 6 },
            xAxis: { type: "category", data: trace.map((r) => String(r.timestamp || "").slice(0, 16)) },
            yAxis: [{ type: "value", name: "Signal" }, { type: "value", name: "CUSUM" }],
            series: [
              { name: "Observed", type: "line", showSymbol: false, data: trace.map((r) => r.actual) },
              { name: "Rolling Median Envelope", type: "line", showSymbol: false, lineStyle: { type: "dashed" }, data: trace.map((r) => r.reconstructed) },
              { name: "CUSUM Max", type: "line", yAxisIndex: 1, showSymbol: false, data: trace.map((r) => r.cusum_max) },
            ],
          }}
        />
      </div>

      <SectionHeader title="Signal Registry & Provenance" />
      <DataTable
        data={d.signals || []}
        pageSize={10}
        exportName={`signals_${datasetId}`}
        columns={[
          { accessorKey: "signal_name", header: "Signal" },
          { accessorKey: "unit", header: "Unit" },
          { accessorKey: "provenance", header: "Provenance", cell: (c) => <Badge tone={provenanceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "missing_pct", header: "Missing %", cell: (c) => `${c.getValue()}%` },
          { accessorKey: "derivation", header: "Derivation Logic" },
        ]}
      />

      <SectionHeader title="Logged Data Quality Events" />
      <DataTable
        data={d.quality_events || []}
        pageSize={10}
        exportName={`quality_events_${datasetId}`}
        columns={[
          { accessorKey: "id", header: "ID" },
          { accessorKey: "asset_id", header: "Asset" },
          { accessorKey: "signal_name", header: "Signal" },
          { accessorKey: "event_type", header: "Event Type" },
          { accessorKey: "severity", header: "Severity", cell: (c) => <Badge tone={c.getValue() === "HIGH" ? "crit" : c.getValue() === "MEDIUM" ? "warn" : "info"}>{String(c.getValue())}</Badge> },
          { accessorKey: "count", header: "Count" },
          { accessorKey: "details", header: "Details" },
        ]}
      />
    </div>
  );
}

