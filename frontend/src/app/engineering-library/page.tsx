"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";

export default function EngineeringModelLibraryPage() {
  const [domainTab, setDomainTab] = useState<"PV_INVERTER" | "POWER_TRANSFORMER" | "BESS">("PV_INVERTER");
  const [search, setSearch] = useState("");
  const q = useQuery({ queryKey: ["eng-lib"], queryFn: () => apiFetch("/api/v1/engineering/library") });
  const eolQ = useQuery({ queryKey: ["eol-reg"], queryFn: () => apiFetch("/api/v1/multi-asset/eol-warranty") });
  const kgQ = useQuery({ queryKey: ["eng-kg"], queryFn: () => apiFetch("/api/v1/multi-asset/knowledge-graph") });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const d = q.data;
  const eolData = eolQ.data;
  const kgSummary: any[] = (kgQ.data?.summary || []).filter((r: any) => r.asset_type === domainTab);

  const list =
    domainTab === "PV_INVERTER"
      ? (d.pv_inverter_models || [])
      : domainTab === "POWER_TRANSFORMER"
      ? (d.transformer_specs?.models || [])
      : (d.bess_specs?.models || []);

  const domainStatus =
    domainTab === "PV_INVERTER"
      ? "ACTIVE_VALIDATED"
      : domainTab === "POWER_TRANSFORMER"
      ? (d.transformer_specs?.engine_readiness || d.transformer_specs?.status || "DEVELOPMENT_UNCONFIGURED")
      : (d.bess_specs?.engine_readiness || d.bess_specs?.status || "DEVELOPMENT_UNCONFIGURED");

  const filtered = list.filter((m: any) => `${m.display_name} ${m.model_family} ${m.category || ""}`.toLowerCase().includes(search.toLowerCase()));
  const eolRows = (eolData?.criteria || []).filter((c: any) => c.asset_type === domainTab);
  const warrantyNote = eolData?.warranty_policy?.[domainTab];

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Engineering Model Library & EOL Register"
        subtitle={`Deterministic PV, Transformer (IEC 60076-7) & BESS (2-RC ECM/SOH) equations, EOL thresholds & capability contracts (v${d.library_version})`}
        right={
          <div className="flex gap-2">
            {(["PV_INVERTER", "POWER_TRANSFORMER", "BESS"] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setDomainTab(tab)}
                className={`rounded px-3 py-1 text-xs font-semibold ${domainTab === tab ? "bg-[#0047AB] text-white" : "border border-[#6D8196]/45 text-slate-300"}`}
              >
                {tab}
              </button>
            ))}
          </div>
        }
      />

      <input
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Search physics equation, thermal RC, Rainflow, IEC 60076-7, 2-RC ECM..."
        className="w-full max-w-md rounded border border-[#6D8196]/45 bg-navy-950 px-3 py-1.5 text-xs"
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {filtered.map((m: any) => (
          <div key={m.model_family} className="aegis-card space-y-2 p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">{m.display_name}</span>
              <Badge tone="ok">{domainStatus}</Badge>
            </div>
            <div className="font-mono text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">Family: {m.model_family} · Asset Class: {domainTab}</div>
            <div><strong>Required Signals:</strong> {(m.required_signals || []).join(", ") || "None"}</div>
            <div><strong>Required Parameters:</strong> {(m.required_config || []).join(", ") || "None"}</div>
            {m.assumptions && <div><strong>Assumptions:</strong> {(m.assumptions || []).join("; ")}</div>}
            {m.prohibited_claims && <div className="text-amber-600 dark:text-amber-300"><strong>Boundary:</strong> {(m.prohibited_claims || []).join("; ")}</div>}
          </div>
        ))}
      </div>

      {eolRows.length > 0 && (
        <div className="space-y-3">
          <SectionHeader
            title={`Component EOL Criteria & Warranty Separation (${domainTab})`}
            subtitle={warrantyNote ? `${warrantyNote.separation_rule}` : "Engineering EOL thresholds are strictly isolated from commercial warranties."}
          />
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {eolRows.map((c: any) => (
              <div key={c.criterion_id} className="aegis-card space-y-1.5 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-[#0047AB] dark:text-[#82C8E5]">{c.criterion_id} · {c.component}</span>
                  <Badge tone={String(c.evidence_status).includes("INSUFFICIENT") ? "warn" : "info"}>{c.evidence_status}</Badge>
                </div>
                <div className="font-semibold">{c.criterion_name}</div>
                <div className="font-mono text-[11px] rounded bg-slate-100 dark:bg-navy-950 p-1.5">{c.equation_or_threshold}</div>
                <div><strong>Source:</strong> {c.source_document} ({c.source_page})</div>
                <div className="text-[#6D8196] dark:text-[#9EB0C2]"><strong>Warranty Notice:</strong> {c.warranty_status}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {kgSummary.length > 0 && (
        <div className="space-y-3">
          <SectionHeader
            title={`Asset -> Component -> Stress -> EOL Knowledge Graph (${domainTab})`}
            subtitle="Gate 1 deterministic engineering causal hierarchy (zero correlation-only links)"
          />
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {kgSummary.map((node: any) => (
              <div key={node.component_id} className="aegis-card space-y-1 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-[#0047AB] dark:text-[#82C8E5]">{node.component_id}</span>
                  <Badge tone={node.relevant_for_rul ? "ok" : "info"}>{node.relevant_for_rul ? "RUL-Relevant" : "Capability / Condition"}</Badge>
                </div>
                <div className="font-semibold">{node.component_name}</div>
                <div className="text-[#6D8196] dark:text-[#9EB0C2]">Subsystem: {node.subsystem} · Causal Edges: {node.edge_count}</div>
                <div className="font-mono text-[11px]">EOL Ref: {node.eol_criterion_id}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
