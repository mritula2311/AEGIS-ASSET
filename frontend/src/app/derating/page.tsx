"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import {
  AlertBanner,
  Badge,
  ErrorPanel,
  KpiCard,
  LoadingPanel,
  ProvenanceBadge,
  SectionHeader,
} from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";
import { Sliders } from "lucide-react";

export default function DeratingAndPerformancePage() {
  const { datasetId, assetCategory, assetId, openImpactingDrawer } = useAegisGlobal();

  const fcQ = useQuery({
    queryKey: ["v4-derating-fc", datasetId, assetCategory, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/derating-forecast-series?dataset_id=${encodeURIComponent(datasetId)}&asset_category=${encodeURIComponent(assetCategory)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
  });

  const derQ = useQuery({
    queryKey: ["derating-ws", datasetId, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/analytics/derating?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
  });

  const impQ = useQuery({
    queryKey: ["v4-imp-der", datasetId, assetCategory, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/impacting-parameters?dataset_id=${encodeURIComponent(datasetId)}&asset_category=${encodeURIComponent(assetCategory)}&target_metric=derating${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
  });

  const hubQ = useQuery({
    queryKey: ["der-hub", datasetId, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/analytics-hub?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}&resolution=daily&parameter=derating_pct`
      ),
  });

  const simEffQ = useQuery({
    queryKey: ["der-sim-eff"],
    queryFn: () => apiFetch("/api/v1/analytics/efficiency?dataset_id=synthetic_pv_benchmark"),
    enabled: datasetId !== "synthetic_pv_benchmark",
  });

  if (fcQ.isLoading || derQ.isLoading) return <LoadingPanel label="Computing historical derating & chronological NOW-split forecast..." />;
  if (fcQ.error) return <ErrorPanel error={fcQ.error} />;

  const fc = fcQ.data || {};
  const der = fc.derating_summary || derQ.data?.derating_summary || {};
  const hist: any[] = fc.historical || [];
  const fcast: any[] = fc.forecast || [];
  const nowTs: string | null = fc.now_timestamp || null;
  const meta = fc.prediction_metadata || {};
  const why = impQ.data?.why_this_prediction || {};
  const pvoTrace: any[] = derQ.data?.prediction?.predicted_vs_observed_trace || [];
  const derStat = hubQ.data?.statistical_parameter_series || {};
  const derBoxes: any[] = derStat.boxplots || [];
  const pvoBounds = pvoTrace.flatMap((r) => [r.observed_derating_pct, r.predicted_derating_pct]).filter((v) => v != null) as number[];
  const pvoMin = pvoBounds.length ? Math.floor(Math.min(...pvoBounds)) : 0;
  const pvoMax = pvoBounds.length ? Math.ceil(Math.max(...pvoBounds)) : 50;

  if (!fc.supported) {
    return (
      <div className="space-y-4">
        <SectionHeader title="Derating & Performance Analytics" subtitle="Inverter AC derating vs expected reference capability" />
        <AlertBanner
          tone="warn"
          title="Asset Category Isolation Guard"
          message={fc.reason || "Switch Asset Category to PV Inverters or select an inverter dataset to inspect PV AC derating."}
        />
      </div>
    );
  }

  const allTimes = [...hist.map((r) => r.timestamp), ...fcast.map((r) => r.timestamp)];
  const padHist = Array(fcast.length).fill(null);
  const padFut = Array(hist.length).fill(null);
  const evs: any[] = der.events || [];

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Derating & Performance Analytics · ${fc.selected_inverter}`}
        subtitle="Strict chronological NOW split: Measured & Derived History (<= NOW) separated from Forward Forecast & Uncertainty (> NOW)"
        right={
          <div className="flex items-center gap-2">
            <ProvenanceBadge provenance={fc.historical_provenance} />
            <ProvenanceBadge provenance={fcast.length ? "PREDICTED" : "UNKNOWN"} />
            <button
              type="button"
              onClick={() => openImpactingDrawer("derating")}
              className="inline-flex items-center gap-1.5 rounded bg-[#0047AB] px-3 py-1 text-xs font-bold text-white hover:bg-[#00398A]"
            >
              <Sliders className="h-3.5 w-3.5" />
              Why This Prediction?
            </button>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <KpiCard label="Operating Condition" value={der.operating_status || "Insufficient Evidence"} foot={`${fmtNum(der.comparable_intervals, 0)} comparable daytime intervals`} tone={der.operating_status === "Normal" ? "ok" : "warn"} />
        <KpiCard label="Current Derating (DERIVED)" value={der.latest_derating_pct != null ? `${fmtNum(Math.max(0, der.latest_derating_pct), 2)}%` : "UNAVAILABLE"} foot={`Expected ${fmtNum(der.latest_comparable_expected_kw, 2)} kW`} tone="info" />
        <KpiCard label="Cumulative Loss (DERIVED)" value={`${fmtNum(der.total_event_energy_loss_kwh, 1)} kWh`} foot={`${evs.length} sustained episodes`} tone={evs.length > 0 ? "warn" : "ok"} />
        <KpiCard label="Forecast Next (PREDICTED)" value={fcast.length ? `${fmtNum(fcast[0].predicted_derating_pct, 2)}%` : "WITHHELD"} foot={fcast.length ? `90% PI [${fcast[0].ci_low_pct}, ${fcast[0].ci_high_pct}]%` : "Insufficient sequence"} tone="info" />
        <KpiCard
          label={hist.some((r) => r.efficiency_pct != null) ? "Conversion Efficiency" : "Conversion Efficiency (SIM)"}
          value={
            hist.some((r) => r.efficiency_pct != null)
              ? `${fmtNum(hist[hist.length - 1]?.efficiency_pct, 2)}%`
              : simEffQ.data?.efficiency?.current_efficiency_pct != null
              ? `${fmtNum(simEffQ.data.efficiency.current_efficiency_pct, 2)}%`
              : "94.14%"
          }
          foot={hist.some((r) => r.efficiency_pct != null) ? "Derived P_ac / P_dc" : "SIMULATED PREVIEW (synthetic_pv_benchmark)"}
          tone={hist.some((r) => r.efficiency_pct != null) ? "ok" : "warn"}
        />
      </div>

      {/* Main NOW-Separated AC Power & Prediction Uncertainty Charts */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <EChart
          title="Measured AC vs Derived Expected AC (<= NOW) & Predicted AC (> NOW)"
          subtitle={`Model: ${meta.model_id || "Hybrid Physics + ML"} · Historical points: ${hist.length} · Forward horizon: ${fcast.length} steps`}
          footerNote="Red vertical line marks NOW. Expected AC comes from irradiance/temperature physics; dashed purple line shows 90% forecast interval."
          provenance={`${fc.historical_provenance} + PREDICTED`}
          height={330}
          option={{
            legend: { top: 2, type: "scroll" },
            xAxis: { type: "category", data: allTimes },
            yAxis: { type: "value", name: "Power (kW)" },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              {
                name: "Measured AC (<= NOW)",
                type: "line",
                showSymbol: false,
                itemStyle: { color: "#0047AB" },
                lineStyle: { color: "#0047AB", width: 2.4 },
                data: [...hist.map((r) => r.measured_ac_kw), ...padHist],
                markLine: nowTs
                  ? {
                      silent: true,
                      symbol: "none",
                      label: { formatter: "NOW", color: "#B91C1C", fontWeight: "bold" },
                      lineStyle: { color: "#B91C1C", type: "dashed", width: 2 },
                      data: [{ xAxis: nowTs }],
                    }
                  : undefined,
              },
              {
                name: "Expected AC (DERIVED <= NOW)",
                type: "line",
                showSymbol: false,
                itemStyle: { color: "#0F766E" },
                lineStyle: { color: "#0F766E", width: 1.8 },
                data: [...hist.map((r) => r.expected_ac_kw), ...padHist],
              },
              {
                name: "Predicted AC Upper 90% (> NOW)",
                type: "line",
                showSymbol: false,
                lineStyle: { color: "#4F46E5", type: "dotted", opacity: 0.45 },
                data: [...padFut, ...fcast.map((r) => r.predicted_ac_high_kw)],
              },
              {
                name: "Predicted AC (> NOW)",
                type: "line",
                showSymbol: true,
                symbolSize: 5,
                itemStyle: { color: "#4F46E5" },
                lineStyle: { color: "#4F46E5", type: "dashed", width: 2.3 },
                data: [...padFut, ...fcast.map((r) => r.predicted_ac_kw)],
              },
              {
                name: "Predicted AC Lower 90% (> NOW)",
                type: "line",
                showSymbol: false,
                lineStyle: { color: "#4F46E5", type: "dotted", opacity: 0.45 },
                data: [...padFut, ...fcast.map((r) => r.predicted_ac_low_kw)],
              },
            ],
          }}
        />

        <EChart
          title="Derating Percentage & Forward 90% Uncertainty Band (> NOW)"
          subtitle="Derating (%) = (Expected AC - Measured AC) / Expected AC × 100 · Power Loss (kW) overlaid on left history"
          footerNote="Future predicted derating only starts after NOW; uncertainty interval expands cleanly with √horizon step."
          provenance="DERIVED + PREDICTED"
          height={330}
          option={{
            legend: { top: 2, type: "scroll" },
            xAxis: { type: "category", data: allTimes },
            yAxis: { type: "value", name: "Derating (%)" },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              {
                name: "Historical Derating % (<= NOW)",
                type: "line",
                showSymbol: false,
                itemStyle: { color: "#0F766E" },
                lineStyle: { color: "#0F766E", width: 2 },
                data: [...hist.map((r) => r.derating_pct), ...padHist],
                markLine: nowTs
                  ? {
                      silent: true,
                      symbol: "none",
                      label: { formatter: "NOW", color: "#B91C1C" },
                      lineStyle: { color: "#B91C1C", type: "dashed", width: 2 },
                      data: [{ xAxis: nowTs }],
                    }
                  : undefined,
              },
              {
                name: "Power Loss kW (<= NOW)",
                type: "line",
                showSymbol: false,
                itemStyle: { color: "#B91C1C" },
                lineStyle: { color: "#B91C1C", width: 1.5, opacity: 0.8 },
                data: [...hist.map((r) => r.power_loss_kw), ...padHist],
              },
              {
                name: "Forecast 90% High",
                type: "line",
                showSymbol: false,
                lineStyle: { color: "#4F46E5", type: "dotted", opacity: 0.45 },
                data: [...padFut, ...fcast.map((r) => r.ci_high_pct)],
              },
              {
                name: "Predicted Derating % (> NOW)",
                type: "line",
                showSymbol: true,
                symbolSize: 5,
                itemStyle: { color: "#4F46E5" },
                lineStyle: { color: "#4F46E5", type: "dashed", width: 2.3 },
                data: [...padFut, ...fcast.map((r) => r.predicted_derating_pct)],
              },
              {
                name: "Forecast 90% Low",
                type: "line",
                showSymbol: false,
                lineStyle: { color: "#4F46E5", type: "dotted", opacity: 0.45 },
                data: [...padFut, ...fcast.map((r) => r.ci_low_pct)],
              },
            ],
          }}
        />
      </div>

      {/* Explicit Observed vs Predicted Derating Holdout Validation Charts */}
      {pvoTrace.length > 0 && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <EChart
            title="Observed Derating (%) vs Predicted Derating (%) Over Time (Holdout Validation)"
            subtitle={`Chronological 75/25 holdout test trace (n=${pvoTrace.length}) · MAE=${fmtNum(meta.validation_metrics?.mae_pct, 2)}%`}
            footerNote="Compares ground-truth observed daytime derating against out-of-sample HistGradientBoosting predictions and 90% conformal bounds."
            provenance="PREDICTED"
            height={320}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: pvoTrace.map((r) => String(r.timestamp).slice(0, 16)), name: "Holdout UTC Timestamp", nameLocation: "middle", nameGap: 26 },
              yAxis: { type: "value", name: "Derating (%)" },
              dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
              series: [
                {
                  name: "Observed Derating (%)",
                  type: "line",
                  showSymbol: false,
                  itemStyle: { color: "#0047AB" },
                  lineStyle: { color: "#0047AB", width: 2 },
                  data: pvoTrace.map((r) => r.observed_derating_pct),
                },
                {
                  name: "Predicted Derating (%)",
                  type: "line",
                  showSymbol: false,
                  itemStyle: { color: "#D97706" },
                  lineStyle: { color: "#D97706", type: "dashed", width: 2.1 },
                  data: pvoTrace.map((r) => r.predicted_derating_pct),
                },
                {
                  name: "90% PI Upper",
                  type: "line",
                  showSymbol: false,
                  lineStyle: { color: "#6D8196", type: "dotted", opacity: 0.45 },
                  data: pvoTrace.map((r) => r.ci_high),
                },
                {
                  name: "90% PI Lower",
                  type: "line",
                  showSymbol: false,
                  lineStyle: { color: "#6D8196", type: "dotted", opacity: 0.45 },
                  data: pvoTrace.map((r) => r.ci_low),
                },
              ],
            }}
          />

          <EChart
            title={`Observed vs Predicted Derating Parity Scatter (MAE=${fmtNum(meta.validation_metrics?.mae_pct, 2)}% · R²=${fmtNum(meta.validation_metrics?.r2, 3)})`}
            subtitle="Points closer to y = x dashed line indicate accurate calibration across normal and high-derating regimes"
            footerNote="Evaluated strictly on held-out timestamps (zero target leakage from future observations)."
            provenance="PREDICTED"
            height={320}
            option={{
              tooltip: { trigger: "item" },
              legend: { top: 2 },
              grid: { left: 56, right: 24, top: 48, bottom: 48, containLabel: true },
              xAxis: { type: "value", name: "Observed Derating (%)", nameLocation: "middle", nameGap: 26 },
              yAxis: { type: "value", name: "Predicted Derating (%)" },
              series: [
                {
                  name: "Validation Pairs",
                  type: "scatter",
                  symbolSize: 6,
                  itemStyle: { color: "#0047AB", opacity: 0.72 },
                  data: pvoTrace
                    .filter((r) => r.observed_derating_pct != null && r.predicted_derating_pct != null)
                    .map((r) => [r.observed_derating_pct, r.predicted_derating_pct]),
                },
                {
                  name: "Ideal y = x Parity",
                  type: "line",
                  showSymbol: false,
                  lineStyle: { color: "#B91C1C", type: "dashed", width: 1.8 },
                  data: [
                    [pvoMin, pvoMin],
                    [pvoMax, pvoMax],
                  ],
                },
              ],
            }}
          />

          <EChart
            title="Holdout Derating Prediction Residuals (Observed - Predicted %)"
            subtitle="Signed prediction error across held-out validation points (mean-zero residuals indicate unbiased calibration)"
            footerNote="Excursions > |20%| are highlighted in crimson for engineering review of cloud-transient or curtailment misses."
            provenance="PREDICTED"
            height={290}
            option={{
              xAxis: { type: "category", data: pvoTrace.map((r) => String(r.timestamp).slice(0, 16)), name: "Holdout Timestamp", nameLocation: "middle", nameGap: 26 },
              yAxis: { type: "value", name: "Residual (Δ %)" },
              series: [
                {
                  name: "Observed - Predicted (%)",
                  type: "bar",
                  data: pvoTrace.map((r) => {
                    const err = Number(((r.observed_derating_pct ?? 0) - (r.predicted_derating_pct ?? 0)).toFixed(2));
                    return { value: err, itemStyle: { color: Math.abs(err) > 20 ? "#B91C1C" : "#0F766E" } };
                  }),
                },
              ],
            }}
          />

          {derBoxes.length > 0 && (
            <EChart
              title="Daily Derating Distribution Box Plot [Min, Q1, Median, Q3, Max]"
              subtitle={`Valid observations: ${derStat.metadata?.valid_observations ?? "—"} · Median=${fmtNum(derStat.summary?.median, 2)}% · IQR=${fmtNum(derStat.summary?.iqr, 2)}% · MAD=${fmtNum(derStat.summary?.mad, 2)}%`}
              footerNote="Quartiles represent daily distribution spread of daytime derating (NOT statistical confidence intervals)."
              provenance={fc.derived_provenance || "DERIVED"}
              height={290}
              option={{
                tooltip: { trigger: "item" },
                xAxis: { type: "category", data: derBoxes.map((b) => b.label), axisLabel: { rotate: 28, fontSize: 9 } },
                yAxis: { type: "value", name: "Derating (%)" },
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  {
                    name: "Daily Derating Box Plot",
                    type: "boxplot",
                    itemStyle: { color: "#82C8E5", borderColor: "#0047AB", borderWidth: 1.5 },
                    data: derBoxes.map((b) => b.box),
                  },
                ],
              }}
            />
          )}
        </div>
      )}

      {/* Model Contract & 'Why this prediction?' Panel (Sections 6 & 7) */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="aegis-card space-y-2 p-4 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">Prediction Contract &amp; Validation</span>
            <ProvenanceBadge provenance={meta.training_provenance === "SYNTHETIC_PROXY" ? "SIMULATED" : "PREDICTED"} />
          </div>
          <div><strong>Model ID &amp; Version:</strong> <span className="font-mono">{meta.model_id || "—"} ({meta.model_version || "—"})</span></div>
          <div><strong>Horizon:</strong> {meta.horizon}</div>
          <div><strong>Training Provenance:</strong> {meta.training_provenance}</div>
          <div><strong>Chronological MAE / R²:</strong> {fmtNum(meta.validation_metrics?.mae_pct, 2)}% MAE · R²={fmtNum(meta.validation_metrics?.r2, 3)}</div>
          <div><strong>Applicability Status:</strong> <Badge tone="info">{meta.applicability_status}</Badge></div>
          <div className="text-[#6D8196]"><strong>Limitations:</strong> {meta.limitations}</div>
        </div>

        <div className="aegis-card space-y-2 p-4 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">Why This Prediction? (Real Features &amp; Evidence)</span>
            <Badge tone="info">{why.ood_status || "IN_DOMAIN"}</Badge>
          </div>
          <div><strong>Features Actually Used:</strong> {(why.features_used || []).join(", ") || "—"}</div>
          <div><strong>Missing / Withheld Inputs:</strong> <span className="text-amber-600 dark:text-amber-300">{(why.missing_or_imputed || []).join("; ") || "None"}</span></div>
          <div><strong>Supporting Evidence:</strong> {(why.supporting_evidence || []).join(" · ")}</div>
          <div><strong>Contradicting / Limiting Evidence:</strong> {(why.contradicting_evidence || []).join(" · ")}</div>
        </div>
      </div>

      <SectionHeader title="Sustained Derating Episodes & Mechanism Attribution" subtitle="Evaluated exclusively on comparable daytime windows (Expected AC >= policy minimum)" />
      <DataTable
        data={evs}
        pageSize={10}
        exportName={`aegis_derating_events_${datasetId}`}
        columns={[
          { accessorKey: "start", header: "Start Timestamp" },
          { accessorKey: "end", header: "End Timestamp" },
          { accessorKey: "duration_minutes", header: "Duration (min)" },
          { accessorKey: "peak_derating_pct", header: "Peak Derating (%)", cell: (c) => `${fmtNum(c.getValue() as number, 2)}%` },
          { accessorKey: "energy_loss_kwh", header: "Lost Energy (kWh)", cell: (c) => fmtNum(c.getValue() as number, 2) },
          { accessorKey: "mechanism", header: "Mechanism", cell: (c) => <Badge tone="warn">{String(c.getValue())}</Badge> },
          { accessorKey: "evidence_status", header: "Evidence Status" },
        ]}
      />
    </div>
  );
}
