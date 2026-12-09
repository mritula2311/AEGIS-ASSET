"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ColumnDef } from "@tanstack/react-table";
import { apiFetch } from "@/lib/api";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

export default function BessIntelligencePage() {
  const [cellId, setCellId] = useState<string>("B0005");
  const [sohEol, setSohEol] = useState<number>(70);

  const q = useQuery({
    queryKey: ["bess-intelligence", cellId, sohEol],
    queryFn: () => apiFetch(`/api/v1/multi-asset/bess-intelligence?cell_id=${encodeURIComponent(cellId)}&soh_eol=${sohEol}`),
  });

  const data = q.data || {};
  const summaries: any[] = data.cell_summaries || [];
  const cycles: any[] = data.cycle_series || [];
  const eng = data.engineering_analysis || {};
  const models = eng.models || {};
  const exp = data.experiments || {};
  const lobo: any[] = exp.soh_lobo_leaderboard || [];
  const rulSummary = exp.rul_validation_summary || {};
  const rulRows: any[] = exp.rul_validation_rows || [];

  const capModel = models.bess_capacity_ageing_and_rul || {};
  const bmsCap = models.bess_bms_capability_derating || {};
  const pcsGate = models.bess_pcs_subsystem_reliability || {};

  const cellCols: ColumnDef<any>[] = [
    { accessorKey: "cell_id", header: "Cell ID", cell: (c) => <span className="font-semibold text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "cycles", header: "Cycles" },
    { accessorKey: "initial_soh_pct", header: "Initial SOH (%)", cell: (c) => fmtNum(c.getValue() as number, 2) },
    { accessorKey: "final_soh_pct", header: "Final SOH (%)", cell: (c) => fmtNum(c.getValue() as number, 2) },
    { accessorKey: "max_cell_temp_c", header: "Max Temp (°C)", cell: (c) => fmtNum(c.getValue() as number, 2) },
    { accessorKey: "eol_crossing_cycle", header: `EOL Cycle (${sohEol}%)`, cell: (c) => (c.getValue() ?? "Not Crossed") },
    { accessorKey: "status", header: "EOL State", cell: (c) => <Badge tone={c.getValue() === "EOL_CROSSED" ? "warn" : "ok"}>{String(c.getValue())}</Badge> },
  ];

  const loboCols: ColumnDef<any>[] = [
    { accessorKey: "model", header: "LOBO SOH Model", cell: (c) => <span className="font-semibold text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "lobo_mean_cell_mae_pct", header: "Mean Held-Out Cell MAE (%)", cell: (c) => fmtNum(c.getValue() as number, 3) },
    { accessorKey: "lobo_mean_cell_rmse_pct", header: "Mean Held-Out Cell RMSE (%)", cell: (c) => fmtNum(c.getValue() as number, 3) },
  ];

  const rulCols: ColumnDef<any>[] = [
    { accessorKey: "cell_id", header: "Cell" },
    { accessorKey: "prefix_frac", header: "Prefix", cell: (c) => `${Math.round(Number(c.getValue()) * 100)}%` },
    { accessorKey: "observed_until_cycle", header: "Obs Cycle" },
    { accessorKey: "true_eol_cycle", header: "True EOL" },
    { accessorKey: "true_remaining_cycles", header: "True RUL" },
    { accessorKey: "pred_remaining_cycles", header: "Pred RUL (Median)" },
    { accessorKey: "error_cycles", header: "Error (Cycles)" },
    { accessorKey: "pi90_covered", header: "90% PI Covered", cell: (c) => <Badge tone={c.getValue() ? "ok" : "warn"}>{c.getValue() ? "YES" : "NO"}</Badge> },
  ];

  if (q.isLoading) return <LoadingPanel label="Loading NASA PCoE 18650 BESS cycling, SOH/RUL particle filter & LOBO validation..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="BESS Cell Degradation, RUL & Separate PCS/BMS Capability"
        subtitle={data.chemistry || "NASA PCoE Zenodo 22964185 public cycling dataset (B0005, B0006, B0007, B0018)"}
        right={
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Select NASA Cell"
              value={cellId}
              onChange={(e) => setCellId(e.target.value)}
              className="rounded border border-[#6D8196]/60 bg-white px-2.5 py-1 text-xs font-semibold text-slate-900 dark:bg-[#0B1726] dark:text-[#E8F1F8]"
            >
              {(data.cells || ["B0005", "B0006", "B0007", "B0018"]).map((cid: string) => (
                <option key={cid} value={cid}>Cell {cid}</option>
              ))}
            </select>
            <select
              aria-label="EOL SOH Threshold"
              value={sohEol}
              onChange={(e) => setSohEol(Number(e.target.value))}
              className="rounded border border-[#6D8196]/60 bg-white px-2.5 py-1 text-xs font-semibold text-slate-900 dark:bg-[#0B1726] dark:text-[#E8F1F8]"
            >
              <option value={80}>SOH EOL 80%</option>
              <option value={70}>SOH EOL 70%</option>
            </select>
            <Badge tone="ok">{data.provenance || "MEASURED_PUBLIC"}</Badge>
            <Badge tone="warn">{data.module_status || "DEVELOPMENT_UNCONFIGURED"}</Badge>
          </div>
        }
      />

      <AlertBanner
        tone="info"
        title="Chemistry Isolation, Engineering vs Warranty EOL & PCS Converter Boundary"
        message={`NASA 18650 cells run strictly under chemistry NASA_LCO_18650 (never merged with LFP or NMC curves). Engineering SOH EOL (${sohEol}%) is isolated from commercial warranties, and PCS converter reliability cleanly abstains (${pcsGate.status || "NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT"}) rather than reusing cell capacity fade.`}
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label={`${data.selected_cell || cellId} Capacity RUL (Median)`} value={capModel.rul_days_median != null ? `${fmtNum(capModel.rul_days_median, 1)} cyc` : (capModel.status || "—")} foot={`90% PI: ${capModel.rul_years_pi90 ? `${fmtNum(capModel.rul_years_pi90[0] * 365.25, 1)}–${fmtNum(capModel.rul_years_pi90[1] * 365.25, 1)} cyc` : "—"}`} tone="ok" />
        <KpiCard label="NASA Prefix RUL Validation MAE" value={rulSummary.rul_mae_cycles != null ? `${fmtNum(rulSummary.rul_mae_cycles, 2)} cyc` : "—"} foot={`PI90 coverage ${fmtNum((rulSummary.pi90_coverage ?? 0) * 100, 1)}% across ${rulSummary.n_rul_forecasts ?? 0} forecasts`} tone="info" />
        <KpiCard label="BMS Charge / Discharge Cap" value={`${fmtNum(bmsCap.p_charge_allowed_kw, 4)} / ${fmtNum(bmsCap.p_discharge_allowed_kw, 4)} kW`} foot={`Chg: ${bmsCap.charge_binding_constraint || "—"}`} tone="warn" />
        <KpiCard label="PCS Converter Subsystem Gate" value="ISOLATED" foot={pcsGate.status || "NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT"} tone="crit" />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="aegis-card p-4">
          <SectionHeader title={`Cell ${data.selected_cell || cellId} Capacity Fade & Peak Temperature`} subtitle="Measured SOH (%) and peak cell temperature across cycling index" />
          <EChart
            height={300}
            option={{
              tooltip: { trigger: "axis" },
              legend: { data: ["SOH (%)", "Max Cell Temp (°C)"], textStyle: { color: "#9EB0C2" } },
              xAxis: { type: "category", data: cycles.map((r) => r.cycle_index), name: "Cycle", axisLabel: { color: "#6D8196" } },
              yAxis: [
                { type: "value", name: "SOH (%)", min: 50, max: 105, axisLabel: { color: "#0047AB" } },
                { type: "value", name: "Temp (°C)", axisLabel: { color: "#C2593F" } },
              ],
              series: [
                {
                  name: "SOH (%)",
                  type: "line",
                  data: cycles.map((r) => r.soh_pct),
                  smooth: true,
                  showSymbol: false,
                  lineStyle: { color: "#0047AB", width: 2.5 },
                  itemStyle: { color: "#0047AB" },
                  markLine: { silent: true, data: [{ yAxis: sohEol, name: "EOL Cutoff" }], lineStyle: { color: "#D97706", type: "dashed" } },
                },
                { name: "Max Cell Temp (°C)", type: "line", yAxisIndex: 1, data: cycles.map((r) => r.cell_temp_max_c), smooth: true, showSymbol: false, lineStyle: { color: "#C2593F", width: 1.8 }, itemStyle: { color: "#C2593F" } },
              ],
            }}
          />
        </div>

        <div className="aegis-card p-4">
          <SectionHeader title="EIS Impedance Growth (R_e & R_ct)" subtitle="Measured electrolyte resistance & charge-transfer impedance on EIS sweep cycles" />
          <EChart
            height={300}
            option={{
              tooltip: { trigger: "axis" },
              legend: { data: ["Electrolyte Re (Ohm)", "Charge-Transfer Rct (Ohm)"], textStyle: { color: "#9EB0C2" } },
              xAxis: { type: "category", data: cycles.map((r) => r.cycle_index), name: "Cycle", axisLabel: { color: "#6D8196" } },
              yAxis: { type: "value", name: "Ohms", axisLabel: { color: "#82C8E5" } },
              series: [
                { name: "Electrolyte Re (Ohm)", type: "line", connectNulls: true, data: cycles.map((r) => r.electrolyte_re_ohm), lineStyle: { color: "#82C8E5", width: 2 }, itemStyle: { color: "#82C8E5" } },
                { name: "Charge-Transfer Rct (Ohm)", type: "line", connectNulls: true, data: cycles.map((r) => r.charge_transfer_rct_ohm), lineStyle: { color: "#6D8196", width: 2 }, itemStyle: { color: "#6D8196" } },
              ],
            }}
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="aegis-card p-4">
          <SectionHeader title="NASA Cell Fleet Summary" subtitle="Cycle life and observed EOL crossings at selected SOH cutoff" />
          <DataTable data={summaries} columns={cellCols} pageSize={6} />
        </div>
        <div className="aegis-card p-4">
          <SectionHeader title="Leave-One-Battery-Out (LOBO) SOH Leaderboard" subtitle="True unseen cell generalisation across B0005, B0006, B0007, B0018" />
          <DataTable data={lobo} columns={loboCols} pageSize={8} />
        </div>
      </div>

      <div className="aegis-card p-4">
        <SectionHeader title="Validated Prefix-to-EOL RUL Backtest Results" subtitle="Honest measured EOL crossing validation at 40%, 55%, and 70% cycle prefixes" />
        <DataTable data={rulRows} columns={rulCols} pageSize={12} />
      </div>
    </div>
  );
}

