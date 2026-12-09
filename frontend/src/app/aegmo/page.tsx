"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Edge, Node } from "@xyflow/react";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { FlowDiagram } from "@/components/diagrams/FlowDiagram";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone } from "@/lib/utils";

const CAP_NODES: Node[] = [
  { id: "asset", position: { x: 0, y: 80 }, data: { label: "Asset (PV_INVERTER)" }, style: { background: "#111C2E", color: "#0047AB", border: "1px solid #0047AB" } },
  { id: "comp", position: { x: 200, y: 80 }, data: { label: "Components (Array / IGBT / Cooling)" }, style: { background: "#111C2E", color: "#E5E7EB", border: "1px solid #82C8E5" } },
  { id: "sig", position: { x: 440, y: 20 }, data: { label: "Signals (Power, Irradiance, Ta, Tj)" }, style: { background: "#111C2E", color: "#E5E7EB", border: "1px solid #3B82F6" } },
  { id: "prm", position: { x: 440, y: 140 }, data: { label: "Parameters (Rack Area, R_th, Fatigue)" }, style: { background: "#111C2E", color: "#F59E0B", border: "1px solid #F59E0B" } },
  { id: "mod", position: { x: 690, y: 80 }, data: { label: "Engineering & ML Models" }, style: { background: "#111C2E", color: "#E5E7EB", border: "1px solid #0047AB" } },
  { id: "ev", position: { x: 910, y: 80 }, data: { label: "Agent 5 Evidence Gate" }, style: { background: "#111C2E", color: "#22C55E", border: "1px solid #22C55E" } },
  { id: "ass", position: { x: 1130, y: 80 }, data: { label: "Health Assessment & VOI" }, style: { background: "#111C2E", color: "#0047AB", border: "1px solid #0047AB" } },
];

const CAP_EDGES: Edge[] = [
  { id: "c1", source: "asset", target: "comp", animated: true },
  { id: "c2", source: "comp", target: "sig", animated: true },
  { id: "c3", source: "comp", target: "prm", animated: true },
  { id: "c4", source: "sig", target: "mod", animated: true },
  { id: "c5", source: "prm", target: "mod", animated: true },
  { id: "c6", source: "mod", target: "ev", animated: true },
  { id: "c7", source: "ev", target: "ass", animated: true },
];

export default function AegmoPage() {
  const { datasetId, assetId } = useAegisGlobal();
  const q = useQuery({
    queryKey: ["aegmo", datasetId, assetId],
    queryFn: () => apiFetch(`/api/v1/aegmo?dataset_id=${encodeURIComponent(datasetId)}&asset_id=${encodeURIComponent(assetId)}`),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const d = q.data;
  const pubAb: any[] = d.ablation_public || [];
  const synAb: any[] = d.ablation_synthetic || [];

  return (
    <div className="space-y-5">
      <SectionHeader
        title="AEGMO Evidence Engine (Adaptive Evidence-Guided Model Orchestration)"
        subtitle={`Capability graph, model applicability gates, Value-of-Information triage & separate B0–B8 ablations (${datasetId})`}
      />

      <FlowDiagram nodes={CAP_NODES} edges={CAP_EDGES} height={240} />

      <SectionHeader title="Constraint-Based Model Applicability Matrix" />
      <DataTable
        data={d.applicability_matrix || []}
        pageSize={10}
        columns={[
          { accessorKey: "display_name", header: "Model Family" },
          { accessorKey: "category", header: "Domain" },
          { accessorKey: "applicability_status", header: "Applicability", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "missing_signals", header: "Missing Signals", cell: (c) => (c.getValue() as string[]).join(", ") || "All satisfied" },
          { accessorKey: "missing_config", header: "Missing Parameters", cell: (c) => (c.getValue() as string[]).join(", ") || "All satisfied" },
          { accessorKey: "reason", header: "Rejection / Limitation Reason" },
        ]}
      />

      <SectionHeader
        title="Value-of-Information (VOI) Triage for Derating, Thermal & Efficiency Inputs"
        subtitle={d.voi_methodology_note || "Documented heuristic triage formula (NOT empirical dollar expected value)"}
      />
      <DataTable
        data={d.value_of_information || []}
        pageSize={8}
        columns={[
          { accessorKey: "missing_item", header: "Missing Input / Parameter", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "voi_score", header: "VOI Triage Index" },
          { accessorKey: "formula", header: "Traceable Formula" },
          { accessorKey: "scoring_method", header: "Method Scope" },
          { accessorKey: "measurement_cost", header: "Acquisition Cost" },
          { accessorKey: "decision_impact", header: "Derating / Thermal Impact" },
        ]}
      />

      <SectionHeader title="B0–B8 Non-Oracle Ablation Benchmarks (Public Measured vs Synthetic Track C — Strictly Separate)" />
      {d.ablation_audit_note && <AlertBanner tone="info" title="Non-Oracle Benchmark Verification" message={d.ablation_audit_note} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <EChart
          title="Public Zenodo 17775544 Ablation (Unsupported vs Correct Abstentions)"
          provenance="MEASURED_PUBLIC + Controlled Injections"
          height={300}
          option={{
            legend: { top: 6 },
            xAxis: { type: "category", data: pubAb.map((r) => r.variant) },
            yAxis: { type: "value" },
            series: [
              { name: "Unsupported Conclusions", type: "bar", itemStyle: { color: "#B91C1C", borderRadius: [4, 4, 0, 0] }, data: pubAb.map((r) => r.unsupported_conclusions) },
              { name: "Correct Abstentions", type: "bar", itemStyle: { color: "#0047AB", borderRadius: [4, 4, 0, 0] }, data: pubAb.map((r) => r.correct_abstentions) },
            ],
          }}
        />
        <EChart
          title="Synthetic Track C Ablation (Unsupported vs Correct Abstentions)"
          provenance="SYNTHETIC_PROXY"
          height={300}
          option={{
            legend: { top: 6 },
            xAxis: { type: "category", data: synAb.map((r) => r.variant) },
            yAxis: { type: "value" },
            series: [
              { name: "Unsupported Conclusions", type: "bar", itemStyle: { color: "#B91C1C", borderRadius: [4, 4, 0, 0] }, data: synAb.map((r) => r.unsupported_conclusions) },
              { name: "Correct Abstentions", type: "bar", itemStyle: { color: "#0047AB", borderRadius: [4, 4, 0, 0] }, data: synAb.map((r) => r.correct_abstentions) },
            ],
          }}
        />
      </div>
    </div>
  );
}

