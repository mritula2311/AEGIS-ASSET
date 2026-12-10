"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone, fmtNum } from "@/lib/utils";

export default function ReliabilityLifetimePage() {
  const { datasetId, assetId } = useAegisGlobal();
  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);

  const q = useQuery({
    queryKey: ["reliability", datasetId, assetId],
    queryFn: () => apiFetch(`/api/v1/analytics/reliability?${qs.toString()}`),
  });
  const expQ = useQuery({
    queryKey: ["multi-asset-experiments"],
    queryFn: () => apiFetch("/api/v1/multi-asset/experiments"),
  });
  const simPvV4Q = useQuery({
    queryKey: ["rel-sim-pv-rul"],
    queryFn: () => apiFetch("/api/v1/v4/asset-health-overview?dataset_id=synthetic_pv_benchmark&asset_category=PV_INVERTER"),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;
  const d = q.data;
  const unc = d.monte_carlo_uncertainty;
  const exp = expQ.data;
  const bessRul = exp?.bess?.rul_validation_summary;
  const bessRows = exp?.bess?.rul_validation_rows || [];
  const trfStatus = exp?.power_transformer?.rul_validation_status;
  const trfReason = exp?.power_transformer?.rul_validation_reason;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Multi-Asset Reliability, Ageing & Validated RUL Engineering"
        subtitle={`ASTM E1049-85 Rainflow, Transformer IEC 60076-7 Abstention & BESS NASA PCoE Public RUL Validation (${datasetId})`}
      />

      <AlertBanner
        tone="warn"
        title="PV Inverter Field Survival / RUL Blocked Without Field Failure Records"
        message={d.weibull_reason}
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiCard
          label="PV Bayerer-Miner RUL (SIM)"
          value={
            (simPvV4Q.data?.kpis || []).find((c: any) => c.key === "remaining_life_assessment")?.display_value ||
            d.fatigue_gate?.status ||
            "Simulated Preview"
          }
          foot="SIMULATED PREVIEW (synthetic_pv_benchmark)"
          tone="warn"
        />
        <KpiCard label="Transformer RUL (ETTh2)" value={trfStatus || "NOT_TESTABLE"} foot={trfReason ? "Oil-temp-only has no EOL ground truth" : ""} tone="warn" />
        <KpiCard label="BESS RUL MAE (NASA PCoE)" value={bessRul ? `${bessRul.rul_mae_cycles} cyc` : "Pending"} foot={bessRul ? `Bias: ${bessRul.rul_bias_cycles} cyc · 90% Cov: ${(bessRul.pi90_coverage * 100).toFixed(1)}%` : "Run experiments"} tone="ok" />
        <KpiCard label="MC Expected PV Power" value={unc ? `${fmtNum(unc.nominal_output, 2)} kW` : "N/A"} foot={unc ? `95% CI [${fmtNum(unc.ci_95_low, 1)}, ${fmtNum(unc.ci_95_high, 1)}]` : ""} />
      </div>

      {unc && (
        <EChart
          title="Monte-Carlo ±1σ Sensitivity Tornado on PV Power Baseline (kW)"
          provenance="DERIVED_FROM_MEASURED"
          height={240}
          option={{
            color: ["#0047AB", "#82C8E5"],
            xAxis: { type: "value", name: "Sensitivity Span (kW)" },
            yAxis: { type: "category", data: unc.sensitivities.map((s: any) => s.parameter) },
            series: [{ type: "bar", data: unc.sensitivities.map((s: any) => s.sensitivity_span) }],
          }}
        />
      )}

      {bessRows.length > 0 && (
        <div className="space-y-2">
          <SectionHeader
            title="Public BESS (NASA PCoE Zenodo 22964185) Forward RUL Validation @ SOH_EOL = 70%"
            subtitle="Strictly evaluated on real measured cell cycling trajectories (B0005, B0006, B0018) with right-censoring awareness on B0007"
          />
          <DataTable
            data={bessRows}
            pageSize={10}
            columns={[
              { accessorKey: "cell_id", header: "Cell ID", cell: (c) => <span className="font-mono font-bold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
              { accessorKey: "prefix_frac", header: "Observed Prefix" },
              { accessorKey: "observed_until_cycle", header: "Obs Cycle" },
              { accessorKey: "true_eol_cycle", header: "True EOL Cycle" },
              { accessorKey: "true_remaining_cycles", header: "True RUL" },
              { accessorKey: "pred_remaining_cycles", header: "Pred PF RUL" },
              { accessorKey: "error_cycles", header: "Error (cyc)" },
              { accessorKey: "pi90_covered", header: "90% PI Covered", cell: (c) => (c.getValue() === true ? <Badge tone="ok">YES</Badge> : c.getValue() === false ? <Badge tone="warn">MISS</Badge> : <Badge tone="info">{String((c.row.original as any).status || "EVALUATED")}</Badge>) },
            ]}
          />
        </div>
      )}

      <SectionHeader title="Persisted Reliability Health Assessments" />
      <DataTable
        data={d.health_assessments || []}
        pageSize={8}
        columns={[
          { accessorKey: "investigation_id", header: "Investigation ID", cell: (c) => <span className="font-mono text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "asset_id", header: "Asset" },
          { accessorKey: "risk_tier", header: "Risk Tier" },
          { accessorKey: "risk_score", header: "Score" },
          { accessorKey: "cpdu_gate_open", header: "CPDU Gate", cell: (c) => (c.getValue() ? <Badge tone="warn">OPEN</Badge> : <Badge tone="ok">NOMINAL</Badge>) },
          { accessorKey: "evidence_status", header: "Evidence Gate", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
        ]}
      />
    </div>
  );
}
