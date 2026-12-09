"use client";

import React, { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ColumnDef } from "@tanstack/react-table";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { fmtNum, provenanceTone } from "@/lib/utils";

export default function ModelLaboratoryPage() {
  const { datasetId, assetId, user } = useAegisGlobal();
  const [trackFilter, setTrackFilter] = useState<string>(datasetId);
  const [selectedModelId, setSelectedModelId] = useState<string>("");

  const q = useQuery({
    queryKey: ["model-comparison", trackFilter],
    queryFn: () => apiFetch(`/api/v1/analytics/model-comparison?dataset_id=${encodeURIComponent(trackFilter)}`),
  });

  const detailQ = useQuery({
    queryKey: ["model-detail", selectedModelId],
    queryFn: () => apiFetch(`/api/v1/models/${encodeURIComponent(selectedModelId)}`),
    enabled: Boolean(selectedModelId),
  });

  const predictMut = useMutation({
    mutationFn: (mId: string) =>
      apiFetch(`/api/v1/models/${encodeURIComponent(mId)}/predict`, {
        method: "POST",
        body: JSON.stringify({ dataset_id: trackFilter, asset_id: assetId, limit_rows: 150 }),
      }),
  });

  const expQ = useQuery({
    queryKey: ["multi-asset-experiments"],
    queryFn: () => apiFetch("/api/v1/multi-asset/experiments"),
  });
  const pvAiBench: any[] = expQ.data?.pv_inverter?.track_a_measured_public?.ai_transformer_and_pinn_benchmark || [];
  const txAiBench: any[] = expQ.data?.power_transformer?.ai_transformer_and_pinn_benchmark || [];
  const bessLobo: any[] = expQ.data?.bess?.soh_lobo_leaderboard || [];

  const models: any[] = useMemo(() => q.data?.models || [], [q.data]);
  const dlCurves: any[] = useMemo(() => q.data?.dl_learning_curves || [], [q.data]);
  const regModels = useMemo(() => models.filter((m) => m.mae !== null && m.mae !== undefined).sort((a, b) => a.mae - b.mae), [models]);

  if (q.isLoading) return <LoadingPanel label="Loading 59-model benchmark registry..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const activeDetail = detailQ.data?.model || models[0];
  const activeId = selectedModelId || activeDetail?.model_id || "";

  const cols: ColumnDef<any>[] = [
    { accessorKey: "name", header: "Model Name", cell: (c) => <span className="font-semibold text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "category", header: "Family" },
    { accessorKey: "target_name", header: "Target" },
    { accessorKey: "target_provenance", header: "Provenance", cell: (c) => <Badge tone={provenanceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
    { accessorKey: "mae", header: "MAE", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "rmse", header: "RMSE", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "r2", header: "R²", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "bias", header: "Bias", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "loio_mean_mae", header: "LOIO MAE", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "pi_cov", header: "PI Cov", cell: (c) => fmtNum(c.getValue() as number, 4) },
    { accessorKey: "train_s", header: "Train (s)" },
    { accessorKey: "inference_ms", header: "Inf (ms)" },
    { accessorKey: "lifecycle", header: "Lifecycle", cell: (c) => <Badge tone={c.getValue() === "APPROVED" ? "ok" : c.getValue() === "DEPRECATED" ? "crit" : "info"}>{String(c.getValue())}</Badge> },
  ];

  // DL Curve groups
  const dlModelNames = Array.from(new Set(dlCurves.map((c) => c.name)));
  const epochs = Array.from(new Set(dlCurves.map((c) => c.epoch))).sort((a, b) => a - b);

  const fiEntries = Object.entries(activeDetail?.feature_importance || {}).map(([k, v]) => [k, Number(v)] as [string, number]).sort((a, b) => b[1] - a[1]);
  const loioEntries = Object.entries(activeDetail?.loio_mae_by_asset || {}).map(([k, v]) => [k, Number(v)] as [string, number]);
  const regimeEntries = Object.entries(activeDetail?.regime_mae || {}).map(([k, v]) => [k, Number(v)] as [string, number]);

  return (
    <div className="space-y-5">
      <SectionHeader
        title="ML & Deep Learning Experimentation Laboratory"
        subtitle="Strict separation between MEASURED_PUBLIC (Track A AC power) and SYNTHETIC_PROXY (Track B thermal/fault) benchmarks"
        right={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => {
                setTrackFilter("zenodo_17775544");
                setSelectedModelId("");
              }}
              className={`rounded px-3 py-1 text-xs font-semibold ${trackFilter === "zenodo_17775544" ? "bg-[#0047AB] text-white " : "border border-[#6D8196]/45 text-slate-300"}`}
            >
              Track A: Zenodo 17775544 (MEASURED_PUBLIC)
            </button>
            <button
              type="button"
              onClick={() => {
                setTrackFilter("synthetic_pv_benchmark");
                setSelectedModelId("");
              }}
              className={`rounded px-3 py-1 text-xs font-semibold ${trackFilter === "synthetic_pv_benchmark" ? "bg-amber-500 " : "border border-[#6D8196]/45 text-slate-300"}`}
            >
              Track B: Synthetic Benchmark (SYNTHETIC_PROXY)
            </button>
          </div>
        }
      />

      {q.data.selection_reports?.[trackFilter] && (
        <AlertBanner
          tone={trackFilter === "zenodo_17775544" ? "ok" : "warn"}
          title={`Model Selection Rationale (${trackFilter})`}
          message={q.data.selection_reports[trackFilter].selection_rationale}
        />
      )}

      <DataTable
        data={models}
        columns={cols}
        pageSize={15}
        searchPlaceholder="Search Ridge, XGBoost, PatchTST, Conformal..."
        exportName={`aegis_leaderboard_${trackFilter}`}
        onRowClick={(r) => setSelectedModelId(r.model_id)}
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <EChart
          title="Holdout MAE & RMSE Comparison"
          provenance={trackFilter === "zenodo_17775544" ? "MEASURED_PUBLIC" : "SYNTHETIC_PROXY"}
          height={350}
          option={{
            legend: { top: 6 },
            xAxis: { type: "category", data: regModels.map((m) => m.name), axisLabel: { rotate: 28, fontSize: 9 } },
            yAxis: { type: "value", name: "Error" },
            series: [
              { name: "MAE", type: "bar", data: regModels.map((m) => m.mae) },
              { name: "RMSE", type: "bar", data: regModels.map((m) => m.rmse) },
            ],
          }}
        />
        <EChart
          title="R² Score & Leave-One-Inverter-Out (LOIO) MAE"
          provenance={trackFilter === "zenodo_17775544" ? "MEASURED_PUBLIC" : "SYNTHETIC_PROXY"}
          height={350}
          option={{
            legend: { top: 6 },
            xAxis: { type: "category", data: regModels.map((m) => m.name), axisLabel: { rotate: 28, fontSize: 9 } },
            yAxis: [{ type: "value", name: "R²" }, { type: "value", name: "LOIO MAE" }],
            series: [
              { name: "R²", type: "bar", data: regModels.map((m) => m.r2) },
              { name: "LOIO MAE", type: "line", yAxisIndex: 1, data: regModels.map((m) => m.loio_mean_mae) },
            ],
          }}
        />
        <EChart
          title="PyTorch Temporal DL Validation MSE Learning Curves"
          provenance="PyTorch State"
          height={320}
          option={{
            legend: { top: 6 },
            xAxis: { type: "category", data: epochs, name: "Epoch" },
            yAxis: { type: "value", name: "Val MSE" },
            series: dlModelNames.map((name) => ({
              name,
              type: "line",
              data: epochs.map((ep) => dlCurves.find((c) => c.name === name && c.epoch === ep)?.val_mse ?? null),
            })),
          }}
        />
        <EChart
          title="Training Duration (s) vs Inference Latency (ms)"
          height={320}
          option={{
            tooltip: { trigger: "item" },
            xAxis: { type: "value", name: "Train (s)" },
            yAxis: { type: "value", name: "Inference (ms)" },
            series: [
              {
                type: "scatter",
                symbolSize: 10,
                data: regModels.filter((m) => m.train_s != null && m.inference_ms != null).map((m) => ({ value: [m.train_s, m.inference_ms], name: m.name })),
              },
            ],
          }}
        />
      </div>

      {/* Selected Model Detail Card & Backend Live Inference */}
      {activeDetail && (
        <div className="aegis-card space-y-4 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#6D8196]/45/40 pb-2">
            <div>
              <h3 className="font-display text-base font-bold text-[#82C8E5]">{activeDetail.name}</h3>
              <p className="font-mono text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                ID: {activeId} · Version: {activeDetail.version} · SHA-256: {String(activeDetail.artifact_checksum || "").slice(0, 16)}… · Protocol: {activeDetail.validation_protocol}
              </p>
            </div>
            <button
              type="button"
              disabled={predictMut.isPending}
              onClick={() => predictMut.mutate(activeId)}
              className="rounded bg-[#0047AB] text-white px-3 py-1.5 text-xs font-bold  hover:bg-[#00398A] disabled:opacity-50"
            >
              {predictMut.isPending ? "Running Backend Inference..." : `Run Live Inference (${user.role})`}
            </button>
          </div>

          <p className="text-xs text-slate-300">
            <strong>Limitations:</strong> {activeDetail.limitations}
          </p>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {fiEntries.length > 0 && (
              <EChart
                title="Feature Importance"
                height={240}
                option={{
                  xAxis: { type: "value" },
                  yAxis: { type: "category", data: fiEntries.map(([k]) => k).reverse(), axisLabel: { fontSize: 10 } },
                  series: [{ type: "bar", data: fiEntries.map(([, v]) => v).reverse() }],
                }}
              />
            )}
            {loioEntries.length > 0 && (
              <EChart
                title="Per-Inverter LOIO MAE"
                height={240}
                option={{
                  xAxis: { type: "category", data: loioEntries.map(([k]) => k) },
                  yAxis: { type: "value", name: "MAE" },
                  series: [{ type: "bar", data: loioEntries.map(([, v]) => v) }],
                }}
              />
            )}
            {regimeEntries.length > 0 && (
              <EChart
                title="Operating Regime MAE"
                height={240}
                option={{
                  xAxis: { type: "category", data: regimeEntries.map(([k]) => k), axisLabel: { fontSize: 9 } },
                  yAxis: { type: "value", name: "MAE" },
                  series: [{ type: "bar", data: regimeEntries.map(([, v]) => v) }],
                }}
              />
            )}
          </div>

          {predictMut.error && <ErrorPanel error={predictMut.error} />}
          {predictMut.data && (
            <EChart
              title={`Backend Live Predictions vs Actuals (${predictMut.data.target_name || "Output"}, n=${predictMut.data.count})`}
              provenance={predictMut.data.target_provenance}
              height={270}
              option={{
                legend: { top: 6 },
                xAxis: { type: "category", data: predictMut.data.predictions.map((p: any) => p.index) },
                yAxis: { type: "value" },
                series: [
                  { name: "Predicted", type: "line" as const, showSymbol: false, data: predictMut.data.predictions.map((p: any) => p.predicted) },
                  ...(predictMut.data.predictions.some((p: any) => p.actual !== undefined)
                    ? [{ name: "Actual", type: "line" as const, showSymbol: false, data: predictMut.data.predictions.map((p: any) => p.actual) }]
                    : []),
                ],
              }}
            />
          )}
        </div>
      )}

      {(pvAiBench.length > 0 || txAiBench.length > 0 || bessLobo.length > 0) && (
        <div className="space-y-4">
          <SectionHeader
            title="AI Transformer, TFT, iTransformer & PINN Multi-Asset Benchmark"
            subtitle="Identical splits comparing LSTM, CNN-LSTM, Vanilla Transformer, PatchTST, Temporal Fusion Transformer, iTransformer & PINN (plus BESS LOBO)"
          />
          {pvAiBench.length > 0 && (
            <DataTable
              data={pvAiBench}
              pageSize={8}
              columns={[
                { accessorKey: "model", header: "Architecture (PV Zenodo 17775544)", cell: (c) => <span className="font-semibold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
                { accessorKey: "mae", header: "MAE (kW)", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "rmse", header: "RMSE (kW)", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "r2", header: "R²", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "smape_pct", header: "sMAPE (%)", cell: (c) => fmtNum(c.getValue() as number, 2) },
                { accessorKey: "pinball_loss", header: "Pinball", cell: (c) => (c.getValue() != null ? fmtNum(c.getValue() as number, 4) : "—") },
                { accessorKey: "pi80_coverage", header: "80% PI Cov", cell: (c) => (c.getValue() != null ? fmtNum(c.getValue() as number, 3) : "—") },
                { accessorKey: "param_count", header: "Params" },
                { accessorKey: "inference_ms", header: "Inf (ms)" },
              ]}
            />
          )}
          {txAiBench.length > 0 && (
            <DataTable
              data={txAiBench}
              pageSize={8}
              columns={[
                { accessorKey: "model", header: "Architecture (Transformer ETTh2 Top-Oil °C)", cell: (c) => <span className="font-semibold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
                { accessorKey: "mae", header: "MAE (°C)", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "rmse", header: "RMSE (°C)", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "r2", header: "R²", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "smape_pct", header: "sMAPE (%)", cell: (c) => fmtNum(c.getValue() as number, 2) },
                { accessorKey: "param_count", header: "Params" },
                { accessorKey: "inference_ms", header: "Inf (ms)" },
              ]}
            />
          )}
          {bessLobo.length > 0 && (
            <DataTable
              data={bessLobo}
              pageSize={8}
              columns={[
                { accessorKey: "model", header: "BESS LOBO SOH Model (NASA PCoE 22964185)", cell: (c) => <span className="font-semibold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
                { accessorKey: "lobo_mean_cell_mae_pct", header: "LOBO Mean MAE (%)", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "rmse", header: "RMSE (%)", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "r2", header: "R²", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "bias", header: "Bias (%)", cell: (c) => fmtNum(c.getValue() as number, 4) },
                { accessorKey: "physical_violations", header: "Phys Viol" },
              ]}
            />
          )}
        </div>
      )}
    </div>
  );
}

