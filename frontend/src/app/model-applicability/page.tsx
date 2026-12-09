"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";

export default function ModelApplicabilityMatrixPage() {
  const q = useQuery({
    queryKey: ["eng-lib-app"],
    queryFn: () => apiFetch("/api/v1/engineering/library"),
  });

  if (q.isLoading) return <LoadingPanel label="Loading multi-asset model applicability gates..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const pvModels: any[] = q.data?.models || [];
  const modules: any[] = q.data?.multi_asset_modules || [];

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Model Applicability Matrix (PV · Transformer · BESS)"
        subtitle="Explicit input signal contracts, datasheet parameter gates, physical assumptions & prohibited cross-asset claims"
      />

      <AlertBanner
        tone="info"
        title="Evidence-First Model Gating"
        message="Models are NEVER selected by historical MAE alone. Every model must pass required-signal coverage, parameter verification, operating envelope, and chemistry/asset class isolation checks."
      />

      <SectionHeader title="Multi-Asset Module Readiness & Contract Registry" />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {modules.map((m) => (
          <div key={m.asset_type} className="aegis-card space-y-2 p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">{m.asset_type}</span>
              <Badge tone={m.status === "ACTIVE_PUBLIC_VALIDATED" ? "ok" : "warn"}>{m.engine_readiness || m.status}</Badge>
            </div>
            <div><strong>Supported Signals:</strong> {m.supported_signal_count}</div>
            <div><strong>Registered Physics/ML Models:</strong> {m.model_count}</div>
          </div>
        ))}
      </div>

      <SectionHeader title="PV Inverter Deterministic & Diagnostic Applicability Specifications" />
      <DataTable
        data={pvModels}
        pageSize={12}
        exportName="aegis_model_applicability_matrix"
        columns={[
          { accessorKey: "display_name", header: "Model Family", cell: (c) => <span className="font-semibold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "category", header: "Task Category" },
          { accessorKey: "required_signals", header: "Required Signals", cell: (c) => ((c.getValue() as string[]) || []).join(", ") },
          { accessorKey: "required_config", header: "Required Parameters", cell: (c) => ((c.getValue() as string[]) || []).join(", ") || "None" },
          { accessorKey: "prohibited_claims", header: "Prohibited / Guarded Claims", cell: (c) => ((c.getValue() as string[]) || []).join("; ") },
        ]}
      />
    </div>
  );
}

