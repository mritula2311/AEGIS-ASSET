"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";

export default function GovernanceAuditPage() {
  const [actorFilter, setActorFilter] = useState("");
  const auditQ = useQuery({
    queryKey: ["gov-audit", actorFilter],
    queryFn: () => apiFetch(`/api/v1/audit?actor=${encodeURIComponent(actorFilter)}`),
  });
  const appQ = useQuery({ queryKey: ["gov-approvals"], queryFn: () => apiFetch("/api/v1/approvals") });
  const verQ = useQuery({ queryKey: ["gov-lifecycle"], queryFn: () => apiFetch("/api/v1/model-lifecycle") });

  if (auditQ.isLoading || appQ.isLoading) return <LoadingPanel />;
  if (auditQ.error) return <ErrorPanel error={auditQ.error} />;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Governance, Approvals & Immutable Audit Log"
        subtitle="Complete audit trail of RBAC logins, model promotions, investigations, uploads & report generation"
        right={
          <input
            value={actorFilter}
            onChange={(e) => setActorFilter(e.target.value)}
            placeholder="Filter by actor..."
            className="rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1 text-xs"
          />
        }
      />

      <SectionHeader title="Engineering Approval Records" />
      <DataTable
        data={appQ.data?.approvals || []}
        pageSize={8}
        exportName="aegis_approvals"
        columns={[
          { accessorKey: "investigation_id", header: "Investigation ID" },
          { accessorKey: "asset_id", header: "Asset" },
          { accessorKey: "reviewer_name", header: "Reviewer" },
          { accessorKey: "reviewer_role", header: "Role" },
          { accessorKey: "decision", header: "Decision", cell: (c) => <Badge tone={c.getValue() === "APPROVED" ? "ok" : c.getValue() === "REJECTED" ? "crit" : "warn"}>{String(c.getValue())}</Badge> },
          { accessorKey: "comments", header: "Comments" },
          { accessorKey: "created_at", header: "Timestamp", cell: (c) => String(c.getValue() || "").slice(0, 19) },
        ]}
      />

      <SectionHeader title="Immutable Platform Audit Log" />
      <DataTable
        data={auditQ.data?.audit_log || []}
        pageSize={12}
        exportName="aegis_audit_log"
        columns={[
          { accessorKey: "id", header: "ID" },
          { accessorKey: "created_at", header: "Timestamp", cell: (c) => String(c.getValue() || "").slice(0, 19) },
          { accessorKey: "actor", header: "Actor" },
          { accessorKey: "role", header: "Role" },
          { accessorKey: "action", header: "Action", cell: (c) => <Badge tone="info">{String(c.getValue())}</Badge> },
          { accessorKey: "entity_type", header: "Entity" },
          { accessorKey: "entity_id", header: "Target ID" },
          { accessorKey: "details_json", header: "Details" },
        ]}
      />

      <SectionHeader title="Model Version Transition History" />
      <DataTable
        data={verQ.data?.versions || []}
        pageSize={8}
        columns={[
          { accessorKey: "model_id", header: "Model ID" },
          { accessorKey: "version", header: "Version" },
          { accessorKey: "lifecycle_state", header: "State" },
          { accessorKey: "promoted_by", header: "Promoted By" },
          { accessorKey: "artifact_checksum", header: "SHA-256", cell: (c) => String(c.getValue() || "").slice(0, 12) },
          { accessorKey: "notes", header: "Notes" },
        ]}
      />
    </div>
  );
}

