"use client";

import React from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone } from "@/lib/utils";

export default function RiskBasedInspectionPage() {
  const { datasetId, user } = useAegisGlobal();
  const q = useQuery({
    queryKey: ["rbi", datasetId],
    queryFn: () => apiFetch(`/api/v1/analytics/inspection?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const approveMut = useMutation({
    mutationFn: ({
      id,
      aid,
      decision,
      approval_scope,
    }: {
      id: string;
      aid: string;
      decision: "APPROVED" | "DEFERRED" | "REJECTED";
      approval_scope: "INSPECTION_RECOMMENDATION" | "ENGINEERING_CONCLUSION";
    }) =>
      apiFetch(`/api/v1/investigations/${encodeURIComponent(id)}/approve`, {
        method: "POST",
        body: JSON.stringify({
          asset_id: aid,
          decision,
          approval_scope,
          comments: `RBI ${approval_scope} decision recorded by ${user.display_name}`,
        }),
      }),
    onSuccess: () => q.refetch(),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const queue: any[] = q.data.queue || [];

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Risk-Based Inspection & Engineer Approval Queue"
        subtitle={q.data.scoring_formula}
      />

      <AlertBanner
        tone="info"
        title="Transparent Advisory Risk Screening"
        message="Risk scores rank engineering inspection priority deterministically; they are NOT calibrated actuarial probabilities of failure."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <EChart
          title="Advisory Probability × Consequence Risk Matrix"
          height={320}
          option={{
            tooltip: { trigger: "item" },
            xAxis: { type: "value", min: 0.5, max: 5.5, name: "Advisory Probability" },
            yAxis: { type: "value", min: 1.0, max: 5.0, name: "Consequence" },
            series: [
              {
                type: "scatter",
                symbolSize: 16,
                data: queue.map((r) => ({ value: [r.probability_score, r.consequence_score], name: `${r.asset_id} (${r.risk_tier})` })),
              },
            ],
          }}
        />
        <EChart
          title="Asset Inspection Priority Scores"
          height={320}
          option={{
            xAxis: { type: "category", data: queue.map((r) => `${r.asset_id} (${r.investigation_id.slice(-5)})`), axisLabel: { rotate: 20, fontSize: 10 } },
            yAxis: { type: "value", max: 100, name: "Risk Score" },
            series: [{ type: "bar", data: queue.map((r) => r.risk_score) }],
          }}
        />
      </div>

      {approveMut.error && <ErrorPanel error={approveMut.error} />}
      <DataTable
        data={queue}
        pageSize={10}
        exportName="aegis_rbi_queue"
        columns={[
          { accessorKey: "investigation_id", header: "Investigation ID", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "asset_id", header: "Asset" },
          { accessorKey: "risk_score", header: "Risk Score" },
          { accessorKey: "risk_tier", header: "Tier" },
          { accessorKey: "evidence_status", header: "Evidence", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "approval_scope", header: "Approval Scope" },
          { accessorKey: "approval_status", header: "Human Decision" },
          {
            id: "actions",
            header: "Inspection vs Conclusion",
            cell: (c) => (
              <div className="flex flex-wrap gap-1">
                <button
                  type="button"
                  onClick={() => approveMut.mutate({ id: c.row.original.investigation_id, aid: c.row.original.asset_id, decision: "APPROVED", approval_scope: "INSPECTION_RECOMMENDATION" })}
                  className="rounded bg-[#0047AB]/20 px-2 py-0.5 text-[11px] font-semibold text-[#82C8E5] hover:bg-[#0047AB]/35"
                >
                  Approve Inspection
                </button>
                <button
                  type="button"
                  disabled={!c.row.original.conclusion_approvable}
                  title={c.row.original.conclusion_approvable ? "Confirm supported engineering conclusion" : "Blocked until evidence_status is SUPPORTED or SUPPORTED_WITH_LIMITATIONS"}
                  onClick={() => approveMut.mutate({ id: c.row.original.investigation_id, aid: c.row.original.asset_id, decision: "APPROVED", approval_scope: "ENGINEERING_CONCLUSION" })}
                  className="rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] font-semibold text-emerald-300 hover:bg-emerald-500/30 disabled:cursor-not-allowed disabled:opacity-35"
                >
                  Confirm Conclusion
                </button>
                <button
                  type="button"
                  onClick={() => approveMut.mutate({ id: c.row.original.investigation_id, aid: c.row.original.asset_id, decision: "DEFERRED", approval_scope: "INSPECTION_RECOMMENDATION" })}
                  className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] font-semibold text-amber-300 hover:bg-amber-500/30"
                >
                  Defer
                </button>
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}

