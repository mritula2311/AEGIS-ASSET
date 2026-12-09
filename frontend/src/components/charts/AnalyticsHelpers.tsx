"use client";

import React from "react";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { fmtNum } from "@/lib/utils";

export function StatMetaStrip({ statData }: { statData: any }) {
  if (!statData || !statData.supported) return null;
  const m = statData.metadata || {};
  const tr = statData.trend || {};
  const sum = statData.summary || {};
  return (
    <div className="aegis-card space-y-1.5 p-3 text-[11px]">
      <div className="flex flex-wrap items-center gap-3 font-medium">
        <span>
          <strong>Valid:</strong> {m.valid_observations ?? sum.valid_count} · <strong>Missing:</strong> {m.missing_observations ?? sum.missing_count} ({m.data_coverage_pct ?? sum.coverage_pct}% coverage)
        </span>
        <span><strong>Mean / Median:</strong> {fmtNum(sum.mean, 3)} / {fmtNum(sum.median, 3)} {statData.unit}</span>
        <span><strong>Q1–Q3 (IQR):</strong> {fmtNum(sum.q1, 3)}–{fmtNum(sum.q3, 3)} (Δ {fmtNum(sum.iqr, 3)})</span>
        <span><strong>MAD:</strong> {fmtNum(sum.mad, 3)} {statData.unit}</span>
        {tr.supported && (
          <span className="rounded bg-[#0047AB]/15 px-1.5 py-0.5 font-mono text-[#0047AB] dark:text-[#82C8E5]">
            OLS Slope: {tr.slope_per_day >= 0 ? "+" : ""}{tr.slope_per_day} {tr.slope_unit} ({tr.slope_per_hour} {tr.unit_hourly}) · {tr.trend_direction}
          </span>
        )}
      </div>
      <div className="flex flex-wrap gap-3 text-[10px] text-[#6D8196] dark:text-[#9EB0C2]">
        <span><strong>Window ({m.timezone || "UTC"}):</strong> {m.aggregation_window}</span>
        <span><strong>Missing policy:</strong> {m.missing_value_treatment}</span>
        {tr.warning && <span className="font-semibold text-amber-700 dark:text-amber-300">⚠ {tr.warning}</span>}
        {tr.disclaimer && <span>· {tr.disclaimer}</span>}
      </div>
    </div>
  );
}

export function StatisticalBandChart({
  title,
  statData,
  provenance,
  height = 310,
}: {
  title?: string;
  statData: any;
  provenance: string;
  height?: number;
}) {
  if (!statData || !statData.supported) {
    return (
      <div className="aegis-card flex flex-col justify-center p-4 text-xs text-[#6D8196] dark:text-[#9EB0C2]">
        <div className="font-semibold text-slate-800 dark:text-[#E8F1F8]">{title || statData?.display_name || "Series Unavailable"}</div>
        <div className="mt-1">{statData?.reason || "Required telemetry signal is absent in the selected dataset/window."}</div>
      </div>
    );
  }
  const b: any[] = statData.buckets || [];
  const xs = b.map((r) => r.timestamp);
  const tr = statData.trend || {};
  const m = statData.metadata || {};
  const sum = statData.summary || {};
  const disp = title || `${statData.display_name} (${statData.resolution.toUpperCase()} Mean, Median, IQR Band & OLS Slope)`;
  const subTxt = `Valid n=${m.valid_observations ?? sum.valid_count} · Missing=${m.missing_observations ?? sum.missing_count} (${m.data_coverage_pct ?? sum.coverage_pct}%) · Mean=${fmtNum(sum.mean, 2)} · Median=${fmtNum(sum.median, 2)} ${statData.unit || ""}${tr.supported ? ` · OLS=${tr.slope_per_day >= 0 ? "+" : ""}${tr.slope_per_day} ${tr.slope_unit}` : ""}`;
  const footTxt = `${m.timezone || "UTC"} aggregation · IQR (Q1–Q3: ${fmtNum(sum.q1, 2)}–${fmtNum(sum.q3, 2)}, MAD=${fmtNum(sum.mad, 2)}) shows observed distribution range (NOT confidence interval). Zero silent interpolation.`;
  return (
    <EChart
      title={disp}
      subtitle={subTxt}
      footerNote={footTxt}
      provenance={provenance}
      height={height}
      option={{
        legend: { top: 2, type: "scroll" },
        xAxis: { type: "category", data: xs },
        yAxis: { type: "value", name: statData.unit || "" },
        dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
        series: [
          { name: "Q3 (Upper Quartile — IQR Dist.)", type: "line", showSymbol: false, lineStyle: { width: 1, type: "dotted", color: "#82C8E5" }, data: b.map((r) => r.q3) },
          { name: "Q1 (Lower Quartile — IQR Dist.)", type: "line", showSymbol: false, lineStyle: { width: 1, type: "dotted", color: "#6D8196" }, data: b.map((r) => r.q1) },
          { name: "Bucket Mean", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2.1 }, data: b.map((r) => r.mean) },
          { name: "Bucket Median", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 1.9 }, data: b.map((r) => r.median) },
          { name: "Moving Avg (7-pt)", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 1.7 }, data: b.map((r) => r.moving_avg) },
          { name: "OLS Elapsed-Time Trend", type: "line", showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C", type: "dashed", width: 2 }, data: b.map((r) => r.ols_trend) },
        ],
      }}
    />
  );
}

export function BoxplotChart({
  title,
  statData,
  provenance,
  height = 300,
}: {
  title?: string;
  statData: any;
  provenance: string;
  height?: number;
}) {
  if (!statData || !statData.supported || !(statData.boxplots || []).length) {
    return (
      <div className="aegis-card flex flex-col justify-center p-4 text-xs text-[#6D8196]">
        <div className="font-semibold text-slate-800 dark:text-[#E8F1F8]">{title || "Box Plot Distribution"}</div>
        <div className="mt-1">{statData?.reason || "Distribution buckets unavailable."}</div>
      </div>
    );
  }
  const boxes: any[] = statData.boxplots || [];
  const sum = statData.summary || {};
  return (
    <EChart
      title={title || `${statData.display_name} ${statData.resolution.toUpperCase()} Box Plot [Min, Q1, Median, Q3, Max]`}
      subtitle={`Buckets: ${boxes.length} · Overall Median=${fmtNum(sum.median, 2)} · Q1=${fmtNum(sum.q1, 2)} · Q3=${fmtNum(sum.q3, 2)} · IQR=${fmtNum(sum.iqr, 2)} · MAD=${fmtNum(sum.mad, 2)} ${statData.unit || ""}`}
      footerNote="Box spans Q1–Q3 (50% IQR distribution range, NOT confidence bounds); whiskers span bucket min–max."
      provenance={provenance}
      height={height}
      option={{
        tooltip: { trigger: "item" },
        xAxis: { type: "category", data: boxes.map((r) => r.label), axisLabel: { rotate: 25, fontSize: 10 } },
        yAxis: { type: "value", name: statData.unit || "" },
        dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
        series: [
          {
            name: "IQR & Whisker Distribution",
            type: "boxplot",
            itemStyle: { color: "#82C8E5", borderColor: "#0047AB", borderWidth: 1.5 },
            data: boxes.map((r) => r.box),
          },
        ],
      }}
    />
  );
}

export function ScatterRegressionChart({
  title,
  scatter,
  provenance,
  height = 300,
}: {
  title: string;
  scatter: any;
  provenance: string;
  height?: number;
}) {
  if (!scatter || !scatter.supported) {
    return (
      <div className="aegis-card flex flex-col justify-center p-4 text-xs text-[#6D8196] dark:text-[#9EB0C2]">
        <div className="font-semibold text-slate-800 dark:text-[#E8F1F8]">{title}</div>
        <div className="mt-1">{scatter?.reason || "Required paired signals are absent in this dataset."}</div>
      </div>
    );
  }
  const pts: any[] = scatter.points || [];
  const groups = Array.from(new Set(pts.map((p) => p.group)));
  const regLine: any[] = scatter.regression_line || [];
  const subTitle = `n=${scatter.sample_count} · r=${scatter.pearson_r} (p=${scatter.p_value})${scatter.regression_slope != null ? ` · slope=${scatter.regression_slope}` : ""}`;

  return (
    <EChart
      title={title}
      subtitle={subTitle}
      footerNote={scatter.note || "Empirical scatter association does NOT imply standalone physical causality."}
      provenance={provenance}
      height={height}
      option={{
        tooltip: { trigger: "item" },
        legend: { top: 2, type: "scroll" },
        grid: { left: 56, right: 22, top: 48, bottom: 48, containLabel: true },
        xAxis: {
          type: "value",
          name: scatter.x_unit ? `${scatter.x_col} (${scatter.x_unit})` : scatter.x_col,
          nameLocation: "middle",
          nameGap: 26,
        },
        yAxis: {
          type: "value",
          name: scatter.y_unit ? `${scatter.y_col} (${scatter.y_unit})` : scatter.y_col,
        },
        series: [
          ...groups.map((g, i) => ({
            name: g,
            type: "scatter" as const,
            symbolSize: 5,
            itemStyle: { color: AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length], opacity: 0.72 },
            data: pts.filter((p) => p.group === g).map((p) => [p.x, p.y]),
          })),
          ...(regLine.length === 2
            ? [
                {
                  name: "OLS Fit (Corr ≠ Causation)",
                  type: "line" as const,
                  showSymbol: false,
                  lineStyle: { color: "#B91C1C", width: 2, type: "dashed" as const },
                  data: regLine,
                },
              ]
            : []),
        ],
      }}
    />
  );
}

export function HeatmapChart({
  title,
  rows,
  cols,
  cells,
  minVal,
  maxVal,
  provenance,
  height = 330,
  diverging = false,
}: {
  title: string;
  rows: string[];
  cols: string[];
  cells: [number, number, number][];
  minVal?: number;
  maxVal?: number;
  provenance: string;
  height?: number;
  diverging?: boolean;
}) {
  if (!rows.length || !cols.length || !cells.length) {
    return (
      <div className="aegis-card flex flex-col justify-center p-4 text-xs text-[#6D8196]">
        <div className="font-semibold text-slate-800 dark:text-[#E8F1F8]">{title}</div>
        <div className="mt-1">No matrix cells available for the selected scope.</div>
      </div>
    );
  }
  const vals = cells.map((c) => c[2]);
  const vmin = minVal ?? Math.min(...vals);
  const vmax = maxVal ?? Math.max(...vals);
  return (
    <EChart
      title={title}
      subtitle={`Matrix: ${rows.length} × ${cols.length} (${cells.length} valid cells · range ${vmin.toFixed(2)} to ${vmax.toFixed(2)})`}
      footerNote={diverging ? "Diverging scale [-1, +1]: correlation shows linear/rank association only, never causal proof." : "Blank cells represent missing intervals/unmeasured channels (never zero-filled)."}
      provenance={provenance}
      height={height}
      option={{
        tooltip: { position: "top" },
        grid: { left: 100, right: 24, top: 24, bottom: 72 },
        xAxis: { type: "category", data: cols, axisLabel: { rotate: 28, fontSize: 9 }, splitArea: { show: true } },
        yAxis: { type: "category", data: rows, axisLabel: { fontSize: 10 }, splitArea: { show: true } },
        visualMap: {
          min: vmin,
          max: vmax === vmin ? vmin + 1 : vmax,
          calculable: true,
          orient: "horizontal",
          left: "center",
          bottom: 4,
          inRange: {
            color: diverging
              ? ["#B91C1C", "#F59E0B", "#E2E8F0", "#82C8E5", "#0047AB"]
              : ["#0B1220", "#6D8196", "#82C8E5", "#D97706", "#B91C1C"],
          },
        },
        series: [
          {
            name: title,
            type: "heatmap",
            data: cells,
            label: { show: cells.length <= 160, fontSize: 9 },
          },
        ],
      }}
    />
  );
}

