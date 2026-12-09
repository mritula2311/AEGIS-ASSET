"use client";

import React, { useEffect, useRef, useState } from "react";
import * as echarts from "echarts";
import { Download, FileSpreadsheet, Maximize2, X } from "lucide-react";
import { useAegisGlobal } from "@/lib/store";

// Distinct, high-contrast industrial non-neon engineering chart palette anchored on #0047AB, #82C8E5, #6D8196
export const AEGIS_CHART_PALETTE = [
  "#0047AB", // Cobalt Blue
  "#D97706", // Industrial Amber
  "#0F766E", // Deep Slate Teal
  "#B91C1C", // Crimson Alert
  "#82C8E5", // Sky Blue
  "#4F46E5", // Indigo
  "#6D8196", // Steel Slate
  "#15803D", // Forest Green
];

export function EChart({
  option,
  height = 320,
  title,
  subtitle,
  footerNote,
  provenance,
}: {
  option: echarts.EChartsOption;
  height?: number;
  title?: string;
  subtitle?: string;
  footerNote?: string;
  provenance?: string;
}) {
  const divRef = useRef<HTMLDivElement>(null);
  const fullDivRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<echarts.ECharts | null>(null);
  const fullInstRef = useRef<echarts.ECharts | null>(null);
  const { theme } = useAegisGlobal();
  const [isFullScreen, setIsFullScreen] = useState(false);

  const buildMergedOption = (): echarts.EChartsOption => {
    const hasSlider = Array.isArray(option.dataZoom) && option.dataZoom.some((dz: any) => dz?.type === "slider");
    const defaultBottom = hasSlider ? 68 : 48;
    const baseGrid = { left: 56, right: 38, top: 64, bottom: defaultBottom, containLabel: true };
    const mergedGrid =
      option.grid && !Array.isArray(option.grid)
        ? { ...baseGrid, ...option.grid, bottom: Math.max(defaultBottom, Number((option.grid as any).bottom ?? 0)) }
        : option.grid || baseGrid;
    const normalizedDz = Array.isArray(option.dataZoom)
      ? option.dataZoom.map((dz: any) => (dz?.type === "slider" ? { bottom: 6, ...dz } : dz))
      : option.dataZoom;

    return {
      backgroundColor: "transparent",
      textStyle: { color: theme === "dark" ? "#CBD5E1" : "#1E293B" },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: theme === "dark" ? "#121B28" : "#FFFFFF",
        borderColor: "#6D8196",
        textStyle: { color: theme === "dark" ? "#E8F1F8" : "#0F172A", fontSize: 11 },
      },
      color: AEGIS_CHART_PALETTE,
      ...option,
      grid: mergedGrid,
      ...(normalizedDz !== undefined ? { dataZoom: normalizedDz } : {}),
    };
  };

  useEffect(() => {
    if (!divRef.current) return;
    if (instRef.current) {
      instRef.current.dispose();
    }
    const chart = echarts.init(divRef.current, theme === "dark" ? "dark" : undefined);
    instRef.current = chart;
    chart.setOption(buildMergedOption(), true);

    const obs = new ResizeObserver(() => chart.resize());
    obs.observe(divRef.current);
    return () => {
      obs.disconnect();
      chart.dispose();
      instRef.current = null;
    };
  }, [option, theme]);

  useEffect(() => {
    if (!isFullScreen || !fullDivRef.current) return;
    const chart = echarts.init(fullDivRef.current, theme === "dark" ? "dark" : undefined);
    fullInstRef.current = chart;
    chart.setOption(buildMergedOption(), true);
    const obs = new ResizeObserver(() => chart.resize());
    obs.observe(fullDivRef.current);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIsFullScreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      obs.disconnect();
      chart.dispose();
      fullInstRef.current = null;
    };
  }, [isFullScreen, option, theme]);

  const exportPng = (targetInst?: echarts.ECharts | null) => {
    const inst = targetInst || instRef.current;
    if (!inst) return;
    const url = inst.getDataURL({
      type: "png",
      pixelRatio: 2,
      backgroundColor: theme === "dark" ? "#0B111A" : "#ffffff",
    });
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(title || "aegis_chart").toLowerCase().replace(/[^a-z0-9]+/g, "_")}.png`;
    a.click();
  };

  const exportCsv = () => {
    const optAny = option as Record<string, unknown>;
    const xAxisRaw = Array.isArray(optAny.xAxis) ? optAny.xAxis[0] : optAny.xAxis;
    const xData: unknown[] = Array.isArray((xAxisRaw as Record<string, unknown> | undefined)?.data)
      ? ((xAxisRaw as Record<string, unknown>).data as unknown[])
      : [];
    const seriesList = Array.isArray(optAny.series) ? optAny.series : optAny.series ? [optAny.series] : [];
    const lines: string[] = [];

    if (seriesList.length > 0 && xData.length > 0) {
      const headers = ["label_or_timestamp", ...seriesList.map((s: Record<string, unknown>, i: number) => String(s.name || `series_${i + 1}`))];
      lines.push(headers.map((h) => `"${h.replace(/"/g, '""')}"`).join(","));
      xData.forEach((lbl, idx) => {
        const rowVals = seriesList.map((s: Record<string, unknown>) => {
          const d = Array.isArray(s.data) ? s.data[idx] : "";
          const v = d && typeof d === "object" && "value" in (d as Record<string, unknown>) ? (d as Record<string, unknown>).value : d;
          return Array.isArray(v) ? `"${v.join(" | ")}"` : v ?? "";
        });
        lines.push([`"${String(lbl ?? "").replace(/"/g, '""')}"`, ...rowVals].join(","));
      });
    } else if (seriesList.length > 0) {
      lines.push("series,x_or_col,y_or_row,value");
      seriesList.forEach((s: Record<string, unknown>, sIdx: number) => {
        const sName = String(s.name || `series_${sIdx + 1}`).replace(/"/g, '""');
        const arr = Array.isArray(s.data) ? s.data : [];
        arr.forEach((item: unknown, i: number) => {
          const val = item && typeof item === "object" && "value" in (item as Record<string, unknown>) ? (item as Record<string, unknown>).value : item;
          if (Array.isArray(val)) {
            lines.push(`"${sName}",${val[0] ?? i},${val[1] ?? ""},${val[2] ?? ""}`);
          } else {
            lines.push(`"${sName}",${i},"",${val ?? ""}`);
          }
        });
      });
    }

    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(title || "aegis_chart_data").toLowerCase().replace(/[^a-z0-9]+/g, "_")}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <>
      <div className="aegis-card flex flex-col p-3.5">
        <div className="mb-1.5 flex items-start justify-between gap-2 border-b border-[#6D8196]/25 px-1 pb-1.5">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-800 dark:text-[#E8F1F8]">
              <span className="truncate">{title || "Engineering Chart"}</span>
              {provenance && (
                <span
                  className={
                    provenance.includes("SIMULATED")
                      ? "shrink-0 rounded border border-amber-500/45 bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300"
                      : "shrink-0 rounded border border-[#0047AB]/40 bg-[#0047AB]/15 px-1.5 py-0.5 text-[10px] font-semibold text-[#0047AB] dark:border-[#82C8E5]/40 dark:text-[#82C8E5]"
                  }
                >
                  {provenance}
                </span>
              )}
            </div>
            {subtitle && (
              <div className="mt-0.5 truncate text-[10px] text-[#6D8196] dark:text-[#9EB0C2]" title={subtitle}>
                {subtitle}
              </div>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <button
              type="button"
              onClick={exportCsv}
              title="Export Chart Data CSV"
              className="rounded border border-[#6D8196]/50 px-1.5 py-0.5 text-[10px] text-[#6D8196] transition-colors hover:border-[#0047AB] hover:text-[#0047AB] dark:hover:border-[#82C8E5] dark:hover:text-[#82C8E5]"
            >
              <FileSpreadsheet className="inline h-3 w-3" /> CSV
            </button>
            <button
              type="button"
              onClick={() => exportPng()}
              title="Export Chart PNG"
              className="rounded border border-[#6D8196]/50 px-1.5 py-0.5 text-[10px] text-[#6D8196] transition-colors hover:border-[#0047AB] hover:text-[#0047AB] dark:hover:border-[#82C8E5] dark:hover:text-[#82C8E5]"
            >
              <Download className="inline h-3 w-3" /> PNG
            </button>
            <button
              type="button"
              onClick={() => setIsFullScreen(true)}
              title="Open Full-Screen Chart"
              aria-label={`Open Full-Screen ${title || "Chart"}`}
              className="rounded border border-[#6D8196]/50 px-1.5 py-0.5 text-[10px] text-[#6D8196] transition-colors hover:border-[#0047AB] hover:text-[#0047AB] dark:hover:border-[#82C8E5] dark:hover:text-[#82C8E5]"
            >
              <Maximize2 className="inline h-3 w-3" />
            </button>
          </div>
        </div>
        <div ref={divRef} style={{ height }} className="w-full" />
        {footerNote && (
          <div className="mt-1.5 border-t border-[#6D8196]/20 px-1 pt-1 text-[10px] leading-snug text-[#6D8196] dark:text-[#9EB0C2]">
            {footerNote}
          </div>
        )}
      </div>

      {isFullScreen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
        >
          <div className="flex h-[90vh] w-[94vw] flex-col rounded-lg border border-[#6D8196]/50 bg-white p-4 shadow-2xl dark:bg-[#0B111A]">
            <div className="mb-3 flex items-center justify-between border-b border-[#6D8196]/30 pb-2">
              <div>
                <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-[#E8F1F8]">
                  <span>{title || "Full-Screen Chart View"}</span>
                  {provenance && <span className="aegis-badge-muted">{provenance}</span>}
                </div>
                {subtitle && <div className="mt-0.5 text-xs text-[#6D8196] dark:text-[#9EB0C2]">{subtitle}</div>}
              </div>
              <div className="flex items-center gap-2">
                <button type="button" onClick={exportCsv} className="aegis-btn-secondary text-xs">
                  <FileSpreadsheet className="mr-1 inline h-3.5 w-3.5" /> Export CSV
                </button>
                <button type="button" onClick={() => exportPng(fullInstRef.current)} className="aegis-btn-secondary text-xs">
                  <Download className="mr-1 inline h-3.5 w-3.5" /> Export PNG
                </button>
                <button
                  type="button"
                  onClick={() => setIsFullScreen(false)}
                  aria-label="Close Full-Screen Chart"
                  className="aegis-btn-primary text-xs"
                >
                  <X className="mr-1 inline h-3.5 w-3.5" /> Close
                </button>
              </div>
            </div>
            <div ref={fullDivRef} className="w-full flex-1" />
            {footerNote && (
              <div className="mt-2 border-t border-[#6D8196]/25 pt-2 text-xs text-[#6D8196] dark:text-[#9EB0C2]">
                {footerNote}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
