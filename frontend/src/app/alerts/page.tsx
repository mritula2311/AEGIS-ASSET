"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { provenanceTone } from "@/lib/utils";

export default function EngineeringAlertsPage() {
  const { datasetId, assetId, dateStart, dateEnd, user } = useAegisGlobal();
  const [catFilter, setCatFilter] = useState("ALL");

  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["eng-alerts", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/alerts?${qs.toString()}`),
  });

  const ackMut = useMutation({
    mutationFn: ({ alertId, decision }: { alertId: string; decision: "ACKNOWLEDGED" | "RESOLVED" | "ACTIVE" }) =>
      apiFetch(`/api/v1/alerts/${encodeURIComponent(alertId)}/acknowledge`, {
        method: "POST",
        body: JSON.stringify({ decision, notes: `Updated via Engineering Alert Centre by ${user.display_name}` }),
      }),
    onSuccess: () => q.refetch(),
  });

  if (q.isLoading) return <LoadingPanel label="Evaluating governed engineering alert rules & thresholds..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const allAlerts: any[] = d.alerts || [];
  const filtered = catFilter === "ALL" ? allAlerts : allAlerts.filter((a) => a.category === catFilter);
  const activeCnt = allAlerts.filter((a) => a.lifecycle === "ACTIVE").length;
  const ackCnt = allAlerts.filter((a) => a.lifecycle === "ACKNOWLEDGED").length;
  const pol = d.threshold_policy || {};
  const cats = Array.from(new Set(allAlerts.map((a) => a.category)));

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Engineering Alert Centre · ${d.selected_inverter}`}
        subtitle={`Governed thresholds v${pol.policy_version || "1.0.0"} · Traceable observed vs reference values, estimated impact & human acknowledgement`}
        right={<Badge tone={provenanceTone(d.provenance)}>{d.provenance}</Badge>}
      />

      <AlertBanner
        tone="info"
        title="Threshold Governance & Anti-Hardcoding Disclosure"
        message={`${pol.policy_source || "AEGIS Governed Policy"} — Alert severities reflect configured threshold crossings and uncertainty gates, NEVER uncalibrated actuarial failure probabilities.`}
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiCard label="Total Alerts" value={allAlerts.length} foot="Across all alert categories" />
        <KpiCard label="Active Alerts" value={activeCnt} foot="Awaiting acknowledgement" tone={activeCnt > 0 ? "warn" : "ok"} />
        <KpiCard label="Acknowledged" value={ackCnt} foot="Engineer reviewed" />
        <KpiCard label="Policy Version" value={`v${pol.policy_version || "1.0.0"}`} foot="Persisted threshold registry" />
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="text-[#6D8196] dark:text-[#9EB0C2]">Category Filter:</span>
        <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1">
          <option value="ALL">ALL ({allAlerts.length})</option>
          {cats.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>

      {ackMut.error && <ErrorPanel error={ackMut.error} />}
      <DataTable
        data={filtered}
        pageSize={12}
        exportName={`aegis_engineering_alerts_${datasetId}`}
        columns={[
          { accessorKey: "alert_id", header: "Alert ID", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "category", header: "Category" },
          { accessorKey: "inverter_id", header: "Inverter" },
          {
            accessorKey: "severity",
            header: "Severity",
            cell: (c) => <Badge tone={c.getValue() === "HIGH" ? "crit" : c.getValue() === "MEDIUM" ? "warn" : "info"}>{String(c.getValue())}</Badge>,
          },
          { accessorKey: "observed_value", header: "Observed" },
          { accessorKey: "reference_value", header: "Reference & Source" },
          { accessorKey: "threshold", header: "Threshold" },
          { accessorKey: "explanation", header: "Engineering Explanation" },
          { accessorKey: "estimated_impact", header: "Estimated Impact" },
          { accessorKey: "lifecycle", header: "Lifecycle", cell: (c) => <Badge tone={c.getValue() === "ACTIVE" ? "warn" : "ok"}>{String(c.getValue())}</Badge> },
          {
            id: "ack",
            header: "Action",
            cell: (c) => (
              <div className="flex gap-1">
                <button
                  type="button"
                  onClick={() => ackMut.mutate({ alertId: c.row.original.alert_id, decision: "ACKNOWLEDGED" })}
                  className="rounded bg-[#0047AB]/20 px-2 py-0.5 text-[11px] font-semibold text-[#82C8E5] hover:bg-[#0047AB]/35"
                >
                  Ack
                </button>
                <button
                  type="button"
                  onClick={() => ackMut.mutate({ alertId: c.row.original.alert_id, decision: "RESOLVED" })}
                  className="rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] font-semibold text-emerald-300 hover:bg-emerald-500/30"
                >
                  Resolve
                </button>
              </div>
            ),
          },
        ]}
      />
    </div>
  );
}

