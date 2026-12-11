"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Edge, Node } from "@xyflow/react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { API_BASE, apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { FlowDiagram } from "@/components/diagrams/FlowDiagram";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone } from "@/lib/utils";

const CreateInvSchema = z.object({
  asset_id: z.string().min(1, "Select asset"),
  dataset_id: z.string().min(1),
  objective: z.string().min(8, "Describe investigation objective (min 8 chars)"),
  analysis_depth: z.enum(["standard", "deep"]),
  cpdu_window: z.coerce.number().int().min(4).max(36),
  cpdu_z: z.coerce.number().min(1.0).max(4.5),
  cpdu_pmin: z.coerce.number().min(0.2).max(0.95),
  cpdu_qmin: z.coerce.number().min(0.3).max(0.99),
});

type CreateInvValues = z.infer<typeof CreateInvSchema>;

export default function InvestigationsPage() {
  const { datasetId, assetId, user } = useAegisGlobal();
  const qc = useQueryClient();
  const [selectedInvId, setSelectedInvId] = useState<string>("");
  const [streamEvents, setStreamEvents] = useState<any[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [selectedNodeDetail, setSelectedNodeDetail] = useState<any>(null);
  const [approvalScope, setApprovalScope] = useState<"INSPECTION_RECOMMENDATION" | "ENGINEERING_CONCLUSION">("INSPECTION_RECOMMENDATION");

  const listQ = useQuery({
    queryKey: ["investigations-list", datasetId],
    queryFn: () => apiFetch(`/api/v1/investigations?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const aegmoQ = useQuery({
    queryKey: ["aegmo-check", datasetId, assetId],
    queryFn: () => apiFetch(`/api/v1/aegmo?dataset_id=${encodeURIComponent(datasetId)}&asset_id=${encodeURIComponent(assetId)}`),
  });

  const assetsQ = useQuery({
    queryKey: ["inv-assets", datasetId],
    queryFn: () => apiFetch(`/api/v1/assets?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const invs: any[] = listQ.data?.investigations || [];
  const activeInvId = selectedInvId || invs[0]?.id || "";

  const detailQ = useQuery({
    queryKey: ["investigation-detail", activeInvId],
    queryFn: () => apiFetch(`/api/v1/investigations/${encodeURIComponent(activeInvId)}`),
    enabled: Boolean(activeInvId),
  });

  const { register, handleSubmit, formState: { errors } } = useForm<CreateInvValues>({
    resolver: zodResolver(CreateInvSchema),
    values: {
      asset_id: assetId !== "All Assets" ? assetId : assetsQ.data?.assets?.[0]?.asset_id || "INV-1",
      dataset_id: datasetId,
      objective: "Assess operational health, AEGMO model agreement, CPDU persistence, and evidence status.",
      analysis_depth: "standard",
      cpdu_window: 12,
      cpdu_z: 2.5,
      cpdu_pmin: 0.5,
      cpdu_qmin: 0.7,
    },
  });

  const launchMut = useMutation({
    mutationFn: (vals: CreateInvValues) =>
      apiFetch("/api/v1/investigations", {
        method: "POST",
        body: JSON.stringify({ ...vals, asset_type: "PV_INVERTER", operating_mode: datasetId === "synthetic_pv_benchmark" ? "Synthetic Engineering Benchmark" : "Public Historical Data" }),
      }),
    onSuccess: (res) => {
      setSelectedInvId(res.investigation_id);
      qc.invalidateQueries({ queryKey: ["investigations-list"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });

  const runSseStream = () => {
    const targetAsset = assetId !== "All Assets" ? assetId : assetsQ.data?.assets?.[0]?.asset_id || "INV-1";
    const tok = typeof window !== "undefined" ? window.localStorage.getItem("aegis_token") || "" : "";
    setStreamEvents([]);
    setStreaming(true);
    const es = new EventSource(
      `${API_BASE}/api/v1/investigations/stream?asset_id=${encodeURIComponent(targetAsset)}&dataset_id=${encodeURIComponent(datasetId)}&token=${encodeURIComponent(tok)}`
    );
    es.onmessage = (msg) => {
      const payload = JSON.parse(msg.data);
      if (payload.type === "step") {
        setStreamEvents((prev) => [...prev, payload.event]);
      } else if (payload.type === "completed") {
        setSelectedInvId(payload.investigation_id);
        setStreaming(false);
        es.close();
        qc.invalidateQueries({ queryKey: ["investigations-list"] });
      } else if (payload.type === "error") {
        setStreaming(false);
        es.close();
      }
    };
    es.onerror = () => {
      setStreaming(false);
      es.close();
    };
  };

  const approveMut = useMutation({
    mutationFn: ({
      id,
      aid,
      decision,
      scope,
    }: {
      id: string;
      aid: string;
      decision: "APPROVED" | "DEFERRED" | "REJECTED";
      scope: "INSPECTION_RECOMMENDATION" | "ENGINEERING_CONCLUSION";
    }) =>
      apiFetch(`/api/v1/investigations/${encodeURIComponent(id)}/approve`, {
        method: "POST",
        body: JSON.stringify({
          asset_id: aid,
          decision,
          approval_scope: scope,
          comments: `Reviewed (${scope}) via Web Investigation Centre by ${user.display_name}`,
        }),
      }),
    onSuccess: () => detailQ.refetch(),
  });

  const detail = detailQ.data;
  const agentEvents: any[] = detail?.agent_events || [];

  // Interactive 12-node React Flow LangGraph Topology mapped cleanly to real AgentEvent records (incl. Agent 5b SHAP)
  const { rfNodes, rfEdges } = useMemo(() => {
    const workflow = [
      { id: "req", label: "1. Request & Asset Scope", match: "Supervisor" },
      { id: "a0_plan", label: "2. Agent 0: Supervisor Plan", match: "Supervisor" },
      { id: "a1", label: "3. Agent 1: Data Intelligence", match: "Data Intelligence" },
      { id: "a2", label: "4. Agent 2: Sensor Reliability", match: "Sensor Reliability" },
      { id: "a3", label: "5. Agent 3: Operating Context", match: "Operating Context" },
      { id: "a4", label: "6. Agent 4: Engineering & AEGMO", match: "Engineering Investigation" },
      { id: "a5", label: "7. Agent 5: Evidence Gate", match: "Evidence Verification" },
      { id: "retry", label: "8. Retry / Escalate Gate", match: "Retry" },
      { id: "a5b", label: "9. Agent 5b: SHAP & Params", match: "SHAP Explanation" },
      { id: "a6", label: "10. Agent 6a: Health & RUL", match: "Health" },
      { id: "rep", label: "11. Agent 6b: Report Synthesis", match: "Report" },
      { id: "human", label: "12. Human Approval Gate", match: "Approval" },
    ];
    const nodes: Node[] = workflow.map((w, idx) => {
      const ev = agentEvents.find((e) => e.agent_name?.includes(w.match));
      const color = w.id === "a5" || w.id === "a5b" ? "#0047AB" : ev ? "#22C55E" : "#475569";
      return {
        id: w.id,
        position: { x: (idx % 4) * 240, y: Math.floor(idx / 4) * 115 },
        data: { label: `${w.label}${ev ? ` (${ev.runtime_ms}ms)` : ""}` },
        style: { background: "#111C2E", color: "#F8FAFC", border: `1.5px solid ${color}`, borderRadius: 8, fontSize: 11, width: 215 },
      };
    });
    const edges: Edge[] = [
      { id: "e1", source: "req", target: "a0_plan", animated: true },
      { id: "e2", source: "a0_plan", target: "a1", animated: true },
      { id: "e3", source: "a1", target: "a2", animated: true },
      { id: "e4", source: "a2", target: "a3", animated: true },
      { id: "e5", source: "a3", target: "a4", animated: true },
      { id: "e6", source: "a4", target: "a5", animated: true },
      { id: "e7", source: "a5", target: "retry", label: "RETRY_GATE", style: { stroke: "#F59E0B" } },
      { id: "e8", source: "a5", target: "a5b", label: "Gate Checked", style: { stroke: "#22C55E" } },
      { id: "e9", source: "retry", target: "a5b" },
      { id: "e10", source: "a5b", target: "a6", label: "SHAP Explained", style: { stroke: "#0047AB" } },
      { id: "e11", source: "a6", target: "rep" },
      { id: "e12", source: "rep", target: "human", style: { stroke: "#0047AB" } },
    ];
    return { rfNodes: nodes, rfEdges: edges };
  }, [agentEvents]);

  const a5bEvent = agentEvents.find((e) => e.agent_id === "Agent 5b");
  const a5bOut = useMemo(() => {
    if (!a5bEvent?.outputs_json) return null;
    try {
      return JSON.parse(a5bEvent.outputs_json);
    } catch {
      return null;
    }
  }, [a5bEvent]);

  const a6Event = agentEvents.find((e) => e.agent_id === "Agent 6b" || e.agent_id === "Agent 6");
  const engBrief = useMemo(() => {
    if (!a6Event?.outputs_json) return null;
    try {
      return JSON.parse(a6Event.outputs_json)?.engineering_report_brief || null;
    } catch {
      return null;
    }
  }, [a6Event]);

  if (listQ.isLoading) return <LoadingPanel />;
  if (listQ.error) return <ErrorPanel error={listQ.error} />;

  const eligibleModels = (aegmoQ.data?.applicability_matrix || []).filter((m: any) => m.applicable);
  const blockedModels = (aegmoQ.data?.applicability_matrix || []).filter((m: any) => !m.applicable);
  const evRec = detail?.evidence_record;
  const haRec = detail?.health_assessment;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="AI Investigation Centre (LangGraph Supervisor + 6 Specialist Agents)"
        subtitle="Non-bypassable Agent 5 Evidence Gate · Zod-validated launch · Live SSE execution stream"
        right={
          <div className="flex items-center gap-2">
            <select
              value={activeInvId}
              onChange={(e) => setSelectedInvId(e.target.value)}
              className="rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1 text-xs"
            >
              {invs.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.id} · {i.asset_id} ({i.evidence_status})
                </option>
              ))}
            </select>
          </div>
        }
      />

      {/* Investigation Creation Form */}
      <form onSubmit={handleSubmit((v) => launchMut.mutate(v))} className="aegis-card space-y-3 p-4 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-display text-sm font-bold text-[#82C8E5]">Launch New Engineering Investigation</span>
          <span className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
            AEGMO Pre-Screen: <strong className="text-emerald-400">{eligibleModels.length} Eligible</strong> · <strong className="text-amber-400">{blockedModels.length} Blocked</strong> (Unsupported models excluded)
          </span>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Asset ID</label>
            <select {...register("asset_id")} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5">
              {(assetsQ.data?.assets || [{ asset_id: "INV-1" }]).map((a: any) => (
                <option key={a.asset_id} value={a.asset_id}>{a.asset_id}</option>
              ))}
            </select>
          </div>
          <div className="md:col-span-2">
            <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Engineering Objective</label>
            <input {...register("objective")} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5" />
            {errors.objective && <span className="text-red-400">{errors.objective.message}</span>}
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Analysis Depth</label>
            <select {...register("analysis_depth")} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5">
              <option value="standard">Standard AEGMO Audit</option>
              <option value="deep">Deep Diagnostics + VOI</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <div className="flex flex-wrap gap-1.5">
            {eligibleModels.map((m: any) => (
              <Badge key={m.model_family} tone="ok">{m.model_family}</Badge>
            ))}
            {blockedModels.map((m: any) => (
              <Badge key={m.model_family} tone="crit">{m.model_family} (Blocked)</Badge>
            ))}
          </div>

          <div className="flex gap-2">
            <button
              type="button"
              disabled={streaming}
              onClick={runSseStream}
              className="rounded border border-[#0047AB] dark:border-[#82C8E5] px-3 py-1.5 font-bold text-[#82C8E5] hover:bg-[#0047AB]/20 disabled:opacity-50"
            >
              {streaming ? "Streaming SSE..." : "Live SSE Investigation"}
            </button>
            <button
              type="submit"
              disabled={launchMut.isPending}
              className="rounded bg-[#0047AB] text-white px-4 py-1.5 font-bold  hover:bg-[#00398A] disabled:opacity-50"
            >
              {launchMut.isPending ? "Executing LangGraph..." : "Run Synchronously"}
            </button>
          </div>
        </div>
        {launchMut.error && <ErrorPanel error={launchMut.error} />}
      </form>

      {streamEvents.length > 0 && (
        <div className="aegis-card p-3 text-xs">
          <div className="mb-1.5 font-bold text-[#82C8E5]">Live SSE Execution Stream</div>
          <div className="space-y-1">
            {streamEvents.map((ev, idx) => (
              <div key={idx} className="flex items-center justify-between rounded bg-navy-950 px-2.5 py-1">
                <span>Step {ev.step_index} · <strong>{ev.agent_id} ({ev.agent_name})</strong></span>
                <Badge tone="ok">{ev.status} ({ev.runtime_ms}ms)</Badge>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Interactive React Flow Workflow Graph */}
      <SectionHeader title="Interactive LangGraph Investigation Workflow" subtitle="Click any node to inspect execution inputs, outputs & runtime metrics" />
      <FlowDiagram
        nodes={rfNodes}
        edges={rfEdges}
        height={350}
        onNodeClick={(n) => {
          const ev = agentEvents.find((e) => String(n.data.label).toLowerCase().includes(String(e.agent_name).toLowerCase()));
          setSelectedNodeDetail(ev || { note: String(n.data.label) });
        }}
      />

      {selectedNodeDetail && (
        <div className="aegis-elevated p-3 font-mono text-[11px] text-slate-200">
          <div className="mb-1 font-sans text-xs font-bold text-[#82C8E5]">Selected Node Inspection</div>
          <pre className="max-h-48 overflow-auto">{JSON.stringify(selectedNodeDetail, null, 2)}</pre>
        </div>
      )}

      {/* Structured 16-Item Engineering Investigation Brief */}
      {engBrief && (
        <div className="aegis-card space-y-2 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6D8196]/35 pb-2">
            <span className="font-display text-sm font-bold text-[#82C8E5]">Engineering Investigation Summary (Derating, Thermal, SHAP &amp; Efficiency Impact)</span>
            <Badge tone={evidenceTone(engBrief.evidence_status)}>{engBrief.evidence_status}</Badge>
          </div>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-2 lg:grid-cols-3">
            <div><strong className="text-slate-300">1. Problem Detected:</strong> <span className="text-slate-200">{engBrief.problem_detected}</span></div>
            <div><strong className="text-slate-300">2. RUL Gate Status:</strong> <span className="text-slate-200">{engBrief.rul_assessment?.status || "N/A"}</span></div>
            <div><strong className="text-slate-300">3. Capability Status:</strong> <span className="text-slate-200">{engBrief.capability_derating?.binding_constraint || "No active curtailment"}</span></div>
            <div><strong className="text-slate-300">4. Actual vs Expected AC:</strong> <span className="text-slate-200">{engBrief.relevant_parameter_values?.actual_ac_kw ?? "—"} / {engBrief.relevant_parameter_values?.expected_ac_kw ?? "—"} kW</span></div>
            <div><strong className="text-slate-300">5. Efficiency Status:</strong> <span className="text-slate-200">{String(engBrief.relevant_parameter_values?.mean_efficiency_pct ?? "UNAVAILABLE")}</span></div>
            <div><strong className="text-slate-300">6. SHAP Top Contributors:</strong> <span className="text-slate-200">{(engBrief.shap_explainability?.top_contributors || []).slice(0, 2).map((c: any) => `${c.display_name} (${c.mean_abs_shap})`).join(", ") || "See SHAP Workspace"}</span></div>
            <div className="md:col-span-2 lg:col-span-3"><strong className="text-slate-300">7. Recommended Action:</strong> <span className="text-[#82C8E5]">{engBrief.recommended_action}</span></div>
          </div>
        </div>
      )}

      {/* Agent 5b SHAP Explanation & Parameter Attribution Card */}
      {a5bOut && (
        <div className="aegis-card space-y-2 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-display text-sm font-bold text-[#82C8E5]">
              Agent 5b · SHAP Feature Attribution &amp; Parameter Relationship Gate ({a5bOut.explainer_family || "SHAP"})
            </span>
            <div className="flex items-center gap-2">
              <Badge tone={a5bOut.shap_supported ? "ok" : "warn"}>{a5bOut.shap_supported ? "SHAP COMPUTED" : "BLOCKED / ISOLATED"}</Badge>
              <Link href="/shap-explainability" className="rounded bg-[#0047AB] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#00398A]">
                Open Full SHAP Explorer →
              </Link>
            </div>
          </div>
          {a5bOut.shap_supported ? (
            <div className="flex flex-wrap gap-2 text-[11px] text-slate-300">
              <span><strong>Top Drivers:</strong> {(a5bOut.top_contributors || []).join(" · ")}</span>
              <span>| <strong>Constrained Counterfactuals:</strong> {a5bOut.counterfactual_count} tested</span>
            </div>
          ) : (
            <p className="text-[#6D8196] dark:text-[#9EB0C2]">{a5bOut.reason}</p>
          )}
        </div>
      )}

      {/* Evidence Gate & Health Result */}
      {evRec && haRec && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="aegis-card space-y-2 p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm font-bold text-[#82C8E5]">Agent 5 · Mandatory Evidence Gate</span>
              <Badge tone={evidenceTone(evRec.evidence_status)}>{evRec.evidence_status}</Badge>
            </div>
            <p className="text-slate-300">{evRec.rationale}</p>
            <div className="space-y-1 pt-2">
              {(JSON.parse(evRec.checks_json || "[]") as any[]).map((c, idx) => (
                <div key={idx} className="flex items-center justify-between rounded bg-navy-950 px-2.5 py-1.5">
                  <span>{c.check}: <span className="text-[#6D8196] dark:text-[#9EB0C2]">{c.detail}</span></span>
                  <Badge tone={c.passed ? "ok" : "warn"}>{c.passed ? "PASS" : "CHECK"}</Badge>
                </div>
              ))}
            </div>
          </div>

          <div className="aegis-card space-y-2 p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm font-bold text-[#82C8E5]">Agent 6 · Health Assessment & Human Approval</span>
              <Badge tone={haRec.risk_tier === "HIGH" ? "crit" : haRec.risk_tier === "MODERATE" ? "warn" : "ok"}>
                {haRec.risk_tier} ({haRec.risk_score}/100)
              </Badge>
            </div>
            <ul className="list-disc space-y-1 pl-4 text-slate-300">
              {(JSON.parse(haRec.findings_json || "[]") as string[]).map((f, i) => <li key={i}>{f}</li>)}
            </ul>
            <div className="pt-1 font-semibold text-amber-300">Limitations & Evidence Gaps:</div>
            <ul className="list-disc space-y-0.5 pl-4 text-[#6D8196] dark:text-[#9EB0C2]">
              {(JSON.parse(haRec.limitations_json || "[]") as string[]).slice(0, 4).map((l, i) => <li key={i}>{l}</li>)}
            </ul>
            <div className="mt-2 space-y-2 border-t border-[#6D8196]/35 pt-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Approval Scope:</span>
                <select
                  value={approvalScope}
                  onChange={(e) => setApprovalScope(e.target.value as any)}
                  className="rounded border border-[#6D8196]/45 bg-navy-950 px-2 py-1 text-[11px]"
                >
                  <option value="INSPECTION_RECOMMENDATION">Inspection / Measurement Recommendation</option>
                  <option value="ENGINEERING_CONCLUSION">Final Engineering Root-Cause Conclusion</option>
                </select>
              </div>
              <div className="flex gap-2">
                {(["APPROVED", "DEFERRED", "REJECTED"] as const).map((dec) => (
                  <button
                    key={dec}
                    type="button"
                    onClick={() => approveMut.mutate({ id: activeInvId, aid: haRec.asset_id, decision: dec, scope: approvalScope })}
                    className="rounded border border-slate-600 px-3 py-1 font-semibold hover:border-[#82C8E5] hover:text-[#82C8E5]"
                  >
                    Record {dec}
                  </button>
                ))}
              </div>
              <p className="text-[10px] text-[#6D8196] dark:text-[#9EB0C2]">
                Governance rule: approving a follow-up inspection (`INSPECTION_RECOMMENDATION`) is separated from confirming a root cause (`ENGINEERING_CONCLUSION`), which is blocked if evidence status is `{evRec.evidence_status}`.
              </p>
            </div>
            {approveMut.error && <ErrorPanel error={approveMut.error} />}
          </div>
        </div>
      )}

      <SectionHeader title="Agent Execution Timeline & Model Executions" />
      <DataTable
        data={agentEvents}
        pageSize={10}
        columns={[
          { accessorKey: "step_index", header: "Step" },
          { accessorKey: "agent_id", header: "Agent ID" },
          { accessorKey: "agent_name", header: "Name" },
          { accessorKey: "status", header: "Status" },
          { accessorKey: "tool_calls_json", header: "Tools" },
          { accessorKey: "retries", header: "Retries" },
          { accessorKey: "runtime_ms", header: "Duration (ms)" },
        ]}
      />
    </div>
  );
}

