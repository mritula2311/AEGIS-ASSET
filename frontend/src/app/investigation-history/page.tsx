"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone } from "@/lib/utils";

export default function InvestigationHistoryPage() {
  const { datasetId } = useAegisGlobal();
  const [selectedId, setSelectedId] = useState<string>("");

  const listQ = useQuery({
    queryKey: ["inv-hist-all", datasetId],
    queryFn: () => apiFetch(`/api/v1/investigations?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const invs: any[] = listQ.data?.investigations || [];
  const activeId = selectedId || invs[0]?.id || "";
  const detailQ = useQuery({
    queryKey: ["inv-hist-detail", activeId],
    queryFn: () => apiFetch(`/api/v1/investigations/${encodeURIComponent(activeId)}`),
    enabled: Boolean(activeId),
  });

  if (listQ.isLoading) return <LoadingPanel label="Loading persisted investigation history & audit trail..." />;
  if (listQ.error) return <ErrorPanel error={listQ.error} />;

  const detail = detailQ.data || {};
  const evidence = detail.evidence_record || {};
  const health = detail.health_assessment || {};

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Investigation History & Audit Explorer"
        subtitle="Complete persisted multi-agent runs, evidence classifications, checkpoints & human approvals"
      />

      <DataTable
        data={invs}
        pageSize={10}
        exportName={`aegis_investigation_history_${datasetId}`}
        onRowClick={(r) => setSelectedId(r.id)}
        columns={[
          { accessorKey: "id", header: "Investigation ID", cell: (c) => <span className="font-mono font-bold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "asset_id", header: "Asset" },
          { accessorKey: "dataset_id", header: "Dataset" },
          { accessorKey: "status", header: "Workflow Status" },
          { accessorKey: "evidence_status", header: "Evidence Class", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "created_at", header: "Timestamp", cell: (c) => <span className="font-mono text-[11px]">{String(c.getValue() || "").slice(0, 19)}</span> },
        ]}
      />

      {activeId && (
        <div className="aegis-card space-y-3 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6D8196]/25 pb-2">
            <div className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">
              Persisted Record Inspection · {activeId}
            </div>
            <div className="flex items-center gap-2">
              {evidence.evidence_status && <Badge tone={evidenceTone(evidence.evidence_status)}>{evidence.evidence_status}</Badge>}
              {health.risk_tier && <Badge tone="info">Risk Tier: {health.risk_tier}</Badge>}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div><strong>Evidence Rationale:</strong> {evidence.rationale || "No rationale logged"}</div>
            <div><strong>Approval Status:</strong> {(detail.approvals || [])[0]?.decision || "PENDING_HUMAN_REVIEW"}</div>
          </div>

          {health.summary && (
            <div className="rounded border border-[#6D8196]/25 bg-navy-950/40 p-3">{health.summary}</div>
          )}
        </div>
      )}
    </div>
  );
}

