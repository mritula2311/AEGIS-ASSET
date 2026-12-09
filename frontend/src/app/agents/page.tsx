"use client";

import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Edge, Node } from "@xyflow/react";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { FlowDiagram } from "@/components/diagrams/FlowDiagram";
import { MermaidBlock } from "@/components/diagrams/MermaidBlock";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone } from "@/lib/utils";

const SECTION_10_STAGES = [
  { id: "data_in", label: "Data Input", agent: "Data Input" },
  { id: "supervisor", label: "Supervisor / Orchestrator", agent: "Agent 0" },
  { id: "a1", label: "Data Intelligence Agent", agent: "Agent 1" },
  { id: "a2", label: "Sensor Reliability Agent", agent: "Agent 2" },
  { id: "a3", label: "Operating Context Agent", agent: "Agent 3" },
  { id: "a4", label: "Engineering Investigation Agent", agent: "Agent 4" },
  { id: "toolkit", label: "Deterministic Toolkit", agent: "Tools" },
  { id: "a5", label: "Evidence Verification Agent", agent: "Agent 5" },
  { id: "a6a", label: "Health Assessment Agent", agent: "Agent 6a" },
  { id: "a6b", label: "Report Generation", agent: "Agent 6b" },
  { id: "human", label: "Engineer Review & Approval", agent: "Human HITL" },
];

export default function AgentWorkflowPage() {
  const { datasetId } = useAegisGlobal();
  const [selectedInvId, setSelectedInvId] = useState<string>("");

  const mgmtQ = useQuery({ queryKey: ["agent-mgmt"], queryFn: () => apiFetch("/api/v1/agents/management") });
  const listQ = useQuery({ queryKey: ["inv-list-wf", datasetId], queryFn: () => apiFetch(`/api/v1/investigations?dataset_id=${encodeURIComponent(datasetId)}`) });

  const invs: any[] = listQ.data?.investigations || [];
  const activeInvId = selectedInvId || invs[0]?.id || "";
  const detailQ = useQuery({
    queryKey: ["inv-detail-wf", activeInvId],
    queryFn: () => apiFetch(`/api/v1/investigations/${encodeURIComponent(activeInvId)}`),
    enabled: Boolean(activeInvId),
  });

  const events: any[] = detailQ.data?.agent_events || [];
  const tools: any[] = detailQ.data?.tool_executions || [];
  const evidence = detailQ.data?.evidence_record || {};
  const approval = (detailQ.data?.approvals || [])[0];
  const retryTriggered = events.some((e) => String(e.status || "").includes("RETRY") || String(e.agent_id || "").includes("retry"));

  const { nodes, edges } = useMemo(() => {
    const evByKey = new Map<string, any>();
    for (const ev of events) {
      evByKey.set(String(ev.agent_id || ev.node_name || ""), ev);
    }

    const ns: Node[] = SECTION_10_STAGES.map((st, idx) => {
      const executed =
        idx === 0
          ? Boolean(activeInvId)
          : idx === 6
            ? tools.length > 0
            : idx === 10
              ? Boolean(approval)
              : idx === 8 || idx === 9
                ? events.some((e) => {
                    const aid = String(e.agent_id || "").toLowerCase();
                    return aid === "agent 6" || aid.includes(st.agent.toLowerCase());
                  })
                : events.some((e) => {
                    const aid = String(e.agent_id || "").toLowerCase();
                    return aid === st.agent.toLowerCase() || aid.includes(st.id) || aid.includes(st.agent.toLowerCase());
                  });
      const failed = evidence.evidence_status === "INSUFFICIENT_EVIDENCE" && idx === 7;
      const border = failed ? "#B91C1C" : executed ? "#0047AB" : "#6D8196";
      const bg = failed ? "#3b1219" : executed ? "#102342" : "#111926";
      const statusTxt = idx === 10 ? (approval ? approval.decision : "PENDING HUMAN REVIEW") : executed ? "EXECUTED" : "NOT EXECUTED";
      return {
        id: st.id,
        position: { x: (idx % 4) * 235, y: Math.floor(idx / 4) * 105 },
        data: { label: `${idx + 1}. ${st.label}\n[${statusTxt}]` },
        style: {
          width: 210,
          fontSize: 10,
          fontWeight: 600,
          color: "#E8F1F8",
          background: bg,
          border: `2px solid ${border}`,
          borderRadius: 8,
          padding: 8,
          whiteSpace: "pre-line",
        },
      };
    });

    const es: Edge[] = [];
    for (let i = 0; i < SECTION_10_STAGES.length - 1; i++) {
      es.push({
        id: `e-${i}`,
        source: SECTION_10_STAGES[i].id,
        target: SECTION_10_STAGES[i + 1].id,
        animated: false, // Never animate unexecuted pipelines (Section 10)
        style: { stroke: activeInvId ? "#82C8E5" : "#6D8196", strokeWidth: 1.8 },
      });
    }
    // Critical Section 10 feedback loop when Evidence Verification flags INSUFFICIENT_EVIDENCE
    es.push({
      id: "e-feedback-insufficient",
      source: "a5",
      target: "supervisor",
      label: retryTriggered ? "RETRY LOOP TRIGGERED (INSUFFICIENT EVIDENCE)" : "Insufficient Evidence Feedback Loop",
      animated: retryTriggered,
      style: { stroke: "#D97706", strokeWidth: 2, strokeDasharray: "5 4" },
      labelStyle: { fill: "#F59E0B", fontSize: 10, fontWeight: 700 },
    });

    return { nodes: ns, edges: es };
  }, [events, tools, evidence, approval, activeInvId, retryTriggered]);

  if (mgmtQ.isLoading) return <LoadingPanel label="Loading LangGraph execution state and agent topology..." />;
  if (mgmtQ.error) return <ErrorPanel error={mgmtQ.error} />;
  const d = mgmtQ.data;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="AI Agent Investigation Workflow (State-Driven)"
        subtitle="Strict LangGraph StateGraph trace, persisted tool outputs, insufficient-evidence feedback loop & mandatory human approval"
        right={
          <div className="flex items-center gap-2">
            <select
              aria-label="Select Investigation Trace"
              value={activeInvId}
              onChange={(e) => setSelectedInvId(e.target.value)}
              className="rounded border border-[#6D8196]/50 bg-navy-950 px-2.5 py-1 text-xs text-slate-100"
            >
              <option value="">No Investigation Selected (Idle Graph)</option>
              {invs.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.id} · {i.asset_id} ({i.evidence_status})
                </option>
              ))}
            </select>
            {evidence.evidence_status && <Badge tone={evidenceTone(evidence.evidence_status)}>{evidence.evidence_status}</Badge>}
          </div>
        }
      />

      <AlertBanner
        tone="info"
        title="No Simulated Animation Policy"
        message="Workflow nodes reflect persisted SQLite checkpoints and execution logs only. Agents that have not executed show NOT EXECUTED; no autonomous OT/setpoint control exists."
      />

      {/* Interactive React Flow Stage Diagram */}
      <div className="aegis-card p-3">
        <FlowDiagram nodes={nodes} edges={edges} height={350} />
      </div>

      {/* Persisted Agent Events & Tool Executions for Active Investigation */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div>
          <SectionHeader title={`Persisted Agent Execution Log (${events.length})`} />
          <DataTable
            data={events}
            pageSize={8}
            columns={[
              { accessorKey: "agent_id", header: "Agent", cell: (c) => <span className="font-mono font-bold text-[#82C8E5]">{String(c.getValue())}</span> },
              { accessorKey: "status", header: "Status", cell: (c) => <Badge tone={String(c.getValue()) === "FAILED" ? "crit" : "info"}>{String(c.getValue())}</Badge> },
              { accessorKey: "summary", header: "Findings / Blocked Dependencies" },
              { accessorKey: "created_at", header: "Timestamp", cell: (c) => <span className="font-mono text-[10px]">{String(c.getValue() || "").slice(0, 19)}</span> },
            ]}
          />
        </div>
        <div>
          <SectionHeader title={`Deterministic Toolkit Calls (${tools.length})`} />
          <DataTable
            data={tools}
            pageSize={8}
            columns={[
              { accessorKey: "tool_name", header: "Tool Name", cell: (c) => <Badge tone="ok">{String(c.getValue())}</Badge> },
              { accessorKey: "agent_id", header: "Agent" },
              { accessorKey: "status", header: "Status" },
              { accessorKey: "runtime_ms", header: "Runtime (ms)" },
            ]}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="aegis-card space-y-2 p-4">
          <div className="text-xs font-bold uppercase tracking-wider text-[#0047AB] dark:text-[#82C8E5]">Compiled LangGraph Topology (Mermaid)</div>
          <MermaidBlock code={d.langgraph_mermaid} />
        </div>
        <div className="aegis-card space-y-3 p-4 text-xs">
          <div className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">10 Agent Responsibilities &amp; Safety Guardrails</div>
          <DataTable
            data={d.agent_specs || []}
            pageSize={10}
            columns={[
              { accessorKey: "agent_id", header: "Agent" },
              { accessorKey: "name", header: "Role" },
              { accessorKey: "responsibility", header: "Responsibility" },
            ]}
          />
        </div>
      </div>
    </div>
  );
}
