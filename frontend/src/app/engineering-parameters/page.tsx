"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

export default function EngineeringParametersRegistryPage() {
  const q = useQuery({
    queryKey: ["eng-params-v4"],
    queryFn: () => apiFetch("/api/v1/multi-asset/parameter-registry"),
  });

  if (q.isLoading) return <LoadingPanel label="Loading versioned multi-asset engineering parameter registry..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const params: any[] = q.data?.parameters || [];
  const blockedCount = params.filter((p) => p.numerical_value == null).length;

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Engineering Parameters Registry (v${q.data?.version || "2.0.0"})`}
        subtitle="Central versioned physical & reliability parameters with exact source citations, page numbers, provenance & non-substitution guard"
      />

      <AlertBanner
        tone="info"
        title="Strict Zero-Silent-Default Policy (`resolve_parameter`)"
        message="Published literature constants (e.g. Ribeiro 2024 Bayerer params, Ramirez 2025 IEC 60076-7 Table 1, Wang 2026 2-RC ECM) require explicit opt-in or asset nameplate matching and NEVER silently populate missing SCADA parameters."
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <KpiCard label="Registered Constants" value={params.length} foot="Across PV, Transformer & BESS" tone="info" />
        <KpiCard label="Published Reference Cited" value={params.filter((p) => p.provenance === "PUBLISHED_REFERENCE").length} foot="Exact page citations verified" tone="ok" />
        <KpiCard label="Explicitly Blocked / Unknown" value={blockedCount} foot="Withheld until site config supplied" tone="warn" />
      </div>

      <DataTable
        data={params}
        pageSize={20}
        exportName="aegis_engineering_parameters_registry"
        columns={[
          { accessorKey: "parameter_id", header: "Parameter ID", cell: (c) => <span className="font-mono text-xs font-bold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "name", header: "Parameter Name" },
          { accessorKey: "asset_scope", header: "Asset Scope" },
          { accessorKey: "component_scope", header: "Component" },
          { accessorKey: "numerical_value", header: "Value", cell: (c) => (c.getValue() != null ? fmtNum(c.getValue() as number, 4) : <span className="font-semibold text-red-500">UNKNOWN / BLOCKED</span>) },
          { accessorKey: "unit", header: "Unit" },
          { accessorKey: "provenance", header: "Provenance", cell: (c) => <ProvenanceBadge provenance={String(c.getValue())} /> },
          { accessorKey: "source", header: "Source Document" },
          { accessorKey: "source_page", header: "Page" },
          { accessorKey: "approval_status", header: "Approval Status", cell: (c) => <Badge tone={String(c.getValue()).includes("BLOCKED") ? "crit" : "info"}>{String(c.getValue())}</Badge> },
        ]}
      />
    </div>
  );
}

