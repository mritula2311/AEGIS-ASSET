"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { provenanceTone } from "@/lib/utils";

export default function ModelRegistryPage() {
  const { user } = useAegisGlobal();
  const [lifecycleFilter, setLifecycleFilter] = useState("ALL");
  const [selModel, setSelModel] = useState("");
  const [targetState, setTargetState] = useState<"REGISTERED" | "EXPERIMENTAL" | "APPROVED" | "DEPRECATED">("APPROVED");
  const [notes, setNotes] = useState("Validated against LOIO & holdout benchmarks.");

  const q = useQuery({
    queryKey: ["model-registry", lifecycleFilter],
    queryFn: () => apiFetch(`/api/v1/models?lifecycle=${encodeURIComponent(lifecycleFilter)}&page_size=200`),
  });

  const mut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/model-lifecycle", {
        method: "POST",
        body: JSON.stringify({ model_id: activeModel, new_status: targetState, notes }),
      }),
    onSuccess: () => q.refetch(),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const models: any[] = q.data?.models || [];
  const activeModel = selModel || models[0]?.model_id || "";

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Model Artifact & Lifecycle Registry"
        subtitle="SHA-256 checksummed binaries · 4-state RBAC governance (`REGISTERED`, `EXPERIMENTAL`, `APPROVED`, `DEPRECATED`)"
        right={
          <select value={lifecycleFilter} onChange={(e) => setLifecycleFilter(e.target.value)} className="rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1 text-xs">
            <option value="ALL">All States</option>
            <option value="REGISTERED">REGISTERED</option>
            <option value="EXPERIMENTAL">EXPERIMENTAL</option>
            <option value="APPROVED">APPROVED</option>
            <option value="DEPRECATED">DEPRECATED</option>
          </select>
        }
      />

      <div className="aegis-card grid grid-cols-1 gap-3 p-4 text-xs md:grid-cols-4">
        <div>
          <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Model ID</label>
          <select value={activeModel} onChange={(e) => setSelModel(e.target.value)} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1.5">
            {models.map((m) => (
              <option key={m.model_id} value={m.model_id}>{m.model_id}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Target Lifecycle State</label>
          <select value={targetState} onChange={(e) => setTargetState(e.target.value as any)} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1.5">
            <option value="REGISTERED">REGISTERED</option>
            <option value="EXPERIMENTAL">EXPERIMENTAL</option>
            <option value="APPROVED">APPROVED (Lead Reviewer+)</option>
            <option value="DEPRECATED">DEPRECATED (Lead Reviewer+)</option>
          </select>
        </div>
        <div>
          <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Governance Notes</label>
          <input value={notes} onChange={(e) => setNotes(e.target.value)} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1.5" />
        </div>
        <div className="flex items-end">
          <button type="button" onClick={() => mut.mutate()} className="w-full rounded bg-[#0047AB] text-white py-1.5 font-bold  hover:bg-[#00398A]">
            Transition ({user.role})
          </button>
        </div>
      </div>

      {mut.error && <ErrorPanel error={mut.error} />}

      <DataTable
        data={models}
        pageSize={15}
        exportName="aegis_model_registry"
        columns={[
          { accessorKey: "model_id", header: "Model ID", cell: (c) => <span className="font-mono text-[11px] text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "version", header: "Ver" },
          { accessorKey: "category", header: "Family" },
          { accessorKey: "dataset_id", header: "Dataset" },
          { accessorKey: "target_name", header: "Target" },
          { accessorKey: "target_provenance", header: "Provenance", cell: (c) => <Badge tone={provenanceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "artifact_path", header: "Artifact" },
          { accessorKey: "artifact_checksum", header: "SHA-256", cell: (c) => <span className="font-mono text-[10px]">{String(c.getValue() || "").slice(0, 12)}…</span> },
          { accessorKey: "lifecycle", header: "Lifecycle", cell: (c) => <Badge tone={c.getValue() === "APPROVED" ? "ok" : c.getValue() === "DEPRECATED" ? "crit" : "info"}>{String(c.getValue())}</Badge> },
        ]}
      />
    </div>
  );
}

