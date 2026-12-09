"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { MermaidBlock } from "@/components/diagrams/MermaidBlock";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";

export default function AgentManagementPage() {
  const q = useQuery({ queryKey: ["agent-mgmt"], queryFn: () => apiFetch("/api/v1/agents/management") });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const d = q.data;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="LangGraph 10-Role Multi-Agent & 16-State Workflow Management"
        subtitle="Compiled StateGraph topology, deterministic @tool inventory, persisted checkpoints & safety limits"
      />

      {d.workflow_states && (
        <div className="aegis-card space-y-2 p-4">
          <div className="text-xs font-bold uppercase tracking-wider text-[#0047AB] dark:text-[#82C8E5]">
            16 Explicit Workflow States ({d.workflow_states.length} governed transitions)
          </div>
          <div className="flex flex-wrap gap-1.5">
            {d.workflow_states.map((st: string, i: number) => (
              <Badge key={st} tone={st === "FAILED" ? "crit" : st.includes("ABSTAIN") || st.includes("RETRY") ? "warn" : "info"}>
                {i + 1}. {st}
              </Badge>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="space-y-2">
          <div className="text-xs font-bold uppercase tracking-wider text-[#0047AB] dark:text-[#82C8E5]">Compiled LangGraph Topology (Mermaid)</div>
          <MermaidBlock code={d.langgraph_mermaid} />
        </div>
        <div className="aegis-card space-y-3 p-4 text-xs">
          <div className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">Registered LangChain Tools &amp; Runtime Guardrails</div>
          <div className="flex flex-wrap gap-1.5">
            {(d.langchain_tools || []).map((t: string) => (
              <Badge key={t} tone="ok">{t}</Badge>
            ))}
          </div>
          <pre className="rounded bg-navy-950 p-2.5 font-mono text-[11px]">{JSON.stringify(d.safety_limits, null, 2)}</pre>
        </div>
      </div>

      <SectionHeader title={`Supervisor & Specialist Agent Specifications (${(d.agent_specs || []).length} Logical Roles)`} />
      <DataTable
        data={d.agent_specs || []}
        pageSize={10}
        columns={[
          { accessorKey: "agent_id", header: "Agent ID", cell: (c) => <span className="font-mono font-bold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "name", header: "Role" },
          { accessorKey: "responsibility", header: "Engineering Responsibility" },
        ]}
      />

      <SectionHeader title="Recent Persisted LangChain Tool Executions" />
      <DataTable
        data={d.recent_tool_executions || []}
        pageSize={10}
        columns={[
          { accessorKey: "investigation_id", header: "Investigation" },
          { accessorKey: "agent_id", header: "Agent" },
          { accessorKey: "tool_name", header: "Tool Name", cell: (c) => <Badge tone="info">{String(c.getValue())}</Badge> },
          { accessorKey: "status", header: "Status" },
          { accessorKey: "runtime_ms", header: "Runtime (ms)" },
          { accessorKey: "outputs_json", header: "Outputs" },
        ]}
      />
    </div>
  );
}
