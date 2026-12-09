"use client";

import React, { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { ColumnDef } from "@tanstack/react-table";
import { apiFetch } from "@/lib/api";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

export default function TransformerIntelligencePage() {
  const q = useQuery({
    queryKey: ["transformer-intelligence"],
    queryFn: () => apiFetch("/api/v1/multi-asset/transformer-intelligence"),
  });

  const data = q.data || {};
  const series: any[] = data.telemetry_series || [];
  const exp = data.experiments || {};
  const classical: any[] = exp.leaderboard || [];
  const aiBench: any[] = exp.ai_transformer_and_pinn_benchmark || [];
  const scenario = data.published_reference_scenario || {};
  const scenarioSeries: any[] = scenario.scenario_series || [];
  const uncfg = data.unconfigured_analysis || {};
  const uncfgModels = uncfg.models || {};

  const combinedRows = useMemo(() => {
    const a = classical.map((r) => ({ ...r, track: "Classical / Physics" }));
    const b = aiBench.map((r) => ({ ...r, track: "DL / AI Transformer / PINN" }));
    return [...a, ...b].sort((x, y) => (x.mae ?? 999) - (y.mae ?? 999));
  }, [classical, aiBench]);

  const modelCols: ColumnDef<any>[] = [
    { accessorKey: "model", header: "Model / Architecture", cell: (c) => <span className="font-semibold text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "track", header: "Family Track" },
    { accessorKey: "mae", header: "MAE (°C)", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "rmse", header: "RMSE (°C)", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "r2", header: "R²", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "smape", header: "sMAPE (%)", cell: (c) => (c.getValue() != null ? fmtNum(c.getValue() as number, 2) : "—") },
  ];

  const sigCols: ColumnDef<any>[] = [
    { accessorKey: "signal", header: "Signal", cell: (c) => <span className="font-mono text-xs text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "unit", header: "Unit" },
    { accessorKey: "role", header: "Engineering Role" },
  ];

  if (q.isLoading) return <LoadingPanel label="Loading ETTh2 transformer telemetry, IEC 60076-7 dynamics & DL benchmarks..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const summary = data.summary || {};

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Power Transformer Intelligence (ETTh2 & IEC 60076-7)"
        subtitle="Public oil temperature & load monitoring, IEC 60076-7 dynamic thermal & Arrhenius cellulose ageing, and honest oil-only RUL abstention"
        right={
          <div className="flex items-center gap-2">
            <Badge tone="info">{data.dataset_id || "transformer_etth2"}</Badge>
            <Badge tone="ok">{data.provenance || "MEASURED_PUBLIC"}</Badge>
            <Badge tone="warn">{data.module_status || "DEVELOPMENT_UNCONFIGURED"}</Badge>
          </div>
        }
      />

      <AlertBanner
        tone="warn"
        title="Strict Provenance & Oil-Only Cellulose RUL Boundary"
        message={`ETTh2 (${data.total_rows || 17420} hourly rows) provides MEASURED_PUBLIC top-oil temperature and 6 load bands without nameplate heat-run constants, winding fiber-optics, or DGA. Unconfigured IEC 60076-7 and cellulose RUL cleanly abstain (${uncfgModels?.iec60076_7_insulation_rul?.status || "NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT"}). Published Sierra Brava 1100 kVA Table 1 curves below are explicitly tagged PUBLISHED_REFERENCE scenarios.`}
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="ETTh2 Top-Oil Temp (Latest)" value={`${fmtNum(summary.latest_top_oil_temp_c, 2)} °C`} foot={`Min ${fmtNum(summary.min_top_oil_temp_c, 1)} °C · Max ${fmtNum(summary.max_top_oil_temp_c, 1)} °C`} tone="info" />
        <KpiCard label="Unconfigured Insulation RUL" value="ABSTAINED" foot={uncfgModels?.iec60076_7_insulation_rul?.status || "NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT"} tone="warn" />
        <KpiCard label="DGA & Oil Moisture Gate" value="BLOCKED" foot={uncfgModels?.transformer_dga_screening?.status || "INSUFFICIENT_EVIDENCE"} tone="crit" />
        <KpiCard label="Scenario Max Hot-Spot (IEC 60076-7)" value={`${fmtNum(scenario.max_simulated_hotspot_c, 2)} °C`} foot={`Ageing V_mean=${fmtNum(scenario.mean_ageing_rate, 4)} · Cap ${scenario.loading_capability?.thermal_loading_capability_kva ?? "—"} kVA`} tone="ok" />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <div className="aegis-card p-4">
          <SectionHeader title="ETTh2 Top-Oil Temperature & High Useful Load" subtitle="Downsampled MEASURED_PUBLIC hourly history across 240 steps" />
          <EChart
            height={300}
            option={{
              tooltip: { trigger: "axis" },
              legend: { data: ["Top-Oil Temp (°C)", "HUFL Load", "MUFL Load"], textStyle: { color: "#9EB0C2" } },
              xAxis: { type: "category", data: series.map((r) => r.timestamp.slice(0, 13)), axisLabel: { color: "#6D8196" } },
              yAxis: [
                { type: "value", name: "Temp (°C)", axisLabel: { color: "#82C8E5" } },
                { type: "value", name: "Load (units)", axisLabel: { color: "#6D8196" } },
              ],
              series: [
                { name: "Top-Oil Temp (°C)", type: "line", data: series.map((r) => r.top_oil_temp_c), smooth: true, showSymbol: false, lineStyle: { color: "#0047AB", width: 2.5 }, itemStyle: { color: "#0047AB" } },
                { name: "HUFL Load", type: "line", yAxisIndex: 1, data: series.map((r) => r.hufl_high_useful_load), smooth: true, showSymbol: false, lineStyle: { color: "#82C8E5", width: 1.8 }, itemStyle: { color: "#82C8E5" } },
                { name: "MUFL Load", type: "line", yAxisIndex: 1, data: series.map((r) => r.mufl_mid_useful_load), smooth: true, showSymbol: false, lineStyle: { color: "#6D8196", width: 1.4, type: "dashed" }, itemStyle: { color: "#6D8196" } },
              ],
            }}
          />
        </div>

        <div className="aegis-card p-4">
          <SectionHeader title="IEC 60076-7 Reference Scenario vs ETTh2 Tail" subtitle={scenario.reference_source || "Published KNAN Table 1 Thermal Trajectory (PUBLISHED_REFERENCE)"} />
          <EChart
            height={300}
            option={{
              tooltip: { trigger: "axis" },
              legend: { data: ["ETTh2 Measured Top-Oil (°C)", "IEC Scenario Top-Oil (°C)", "IEC Scenario Hot-Spot (°C)"], textStyle: { color: "#9EB0C2" } },
              xAxis: { type: "category", data: scenarioSeries.map((r) => r.timestamp.slice(5, 16)), axisLabel: { color: "#6D8196" } },
              yAxis: { type: "value", name: "Temperature (°C)", axisLabel: { color: "#82C8E5" } },
              series: [
                { name: "ETTh2 Measured Top-Oil (°C)", type: "line", data: scenarioSeries.map((r) => r.measured_top_oil_c), showSymbol: false, lineStyle: { color: "#82C8E5", width: 2 }, itemStyle: { color: "#82C8E5" } },
                { name: "IEC Scenario Top-Oil (°C)", type: "line", data: scenarioSeries.map((r) => r.scenario_top_oil_c), showSymbol: false, lineStyle: { color: "#0047AB", width: 2 }, itemStyle: { color: "#0047AB" } },
                { name: "IEC Scenario Hot-Spot (°C)", type: "line", data: scenarioSeries.map((r) => r.scenario_hotspot_c), showSymbol: false, lineStyle: { color: "#C2593F", width: 2, type: "dashed" }, itemStyle: { color: "#C2593F" } },
              ],
            }}
          />
        </div>
      </div>

      <div className="aegis-card p-4">
        <SectionHeader title="ETTh2 Top-Oil Chronological Forecasting Benchmark (Classical + AI Transformers + PINN)" subtitle="Identical chronological holdout across Classical, LSTM/CNN-LSTM, Vanilla Transformer, Informer, Autoformer, FEDformer, PatchTST, TFT, iTransformer & PINN" />
        <DataTable data={combinedRows} columns={modelCols} pageSize={18} />
      </div>

      <div className="aegis-card p-4">
        <SectionHeader title="Transformer Signal Schema & Parameter Boundaries" subtitle="Signals verified dynamically before IEC 60076-7 execution" />
        <DataTable data={data.supported_signals || []} columns={sigCols} pageSize={10} />
      </div>
    </div>
  );
}

