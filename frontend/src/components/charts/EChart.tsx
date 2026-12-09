"use client";

import React, { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { Download } from "lucide-react";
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
  provenance,
}: {
  option: echarts.EChartsOption;
  height?: number;
  title?: string;
  provenance?: string;
}) {
  const divRef = useRef<HTMLDivElement>(null);
  const instRef = useRef<echarts.ECharts | null>(null);
  const { theme } = useAegisGlobal();

  useEffect(() => {
    if (!divRef.current) return;
    if (instRef.current) {
      instRef.current.dispose();
    }
    const chart = echarts.init(divRef.current, theme === "dark" ? "dark" : undefined);
    instRef.current = chart;

    const merged: echarts.EChartsOption = {
      backgroundColor: "transparent",
      textStyle: { color: theme === "dark" ? "#CBD5E1" : "#1E293B" },
      grid: { left: 52, right: 26, top: 42, bottom: 40, containLabel: true },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: theme === "dark" ? "#121B28" : "#FFFFFF",
        borderColor: "#6D8196",
        textStyle: { color: theme === "dark" ? "#E8F1F8" : "#0F172A", fontSize: 11 },
      },
      color: AEGIS_CHART_PALETTE,
      ...option,
    };
    chart.setOption(merged, true);

    const obs = new ResizeObserver(() => chart.resize());
    obs.observe(divRef.current);
    return () => {
      obs.disconnect();
      chart.dispose();
      instRef.current = null;
    };
  }, [option, theme]);

  const exportPng = () => {
    if (!instRef.current) return;
    const url = instRef.current.getDataURL({
      type: "png",
      pixelRatio: 2,
      backgroundColor: theme === "dark" ? "#0B111A" : "#ffffff",
    });
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(title || "aegis_chart").toLowerCase().replace(/\s+/g, "_")}.png`;
    a.click();
  };

  return (
    <div className="aegis-card p-3.5">
      {(title || provenance) && (
        <div className="mb-1.5 flex items-center justify-between gap-2 border-b border-[#6D8196]/25 px-1 pb-1.5">
          <div className="flex items-center gap-2 truncate text-xs font-semibold text-slate-800 dark:text-[#E8F1F8]">
            <span className="truncate">{title}</span>
            {provenance && (
              <span
                className={
                  provenance.includes("SIMULATED")
                    ? "rounded border border-amber-500/45 bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300"
                    : "rounded border border-[#0047AB]/40 bg-[#0047AB]/15 px-1.5 py-0.5 text-[10px] font-semibold text-[#0047AB] dark:border-[#82C8E5]/40 dark:text-[#82C8E5]"
                }
              >
                {provenance}
              </span>
            )}
          </div>
          <button
            type="button"
            onClick={exportPng}
            title="Export Chart PNG"
            className="shrink-0 rounded border border-[#6D8196]/50 px-1.5 py-0.5 text-[10px] text-[#6D8196] transition-colors hover:border-[#0047AB] hover:text-[#0047AB] dark:hover:border-[#82C8E5] dark:hover:text-[#82C8E5]"
          >
            <Download className="inline h-3 w-3" /> PNG
          </button>
        </div>
      )}
      <div ref={divRef} style={{ height }} className="w-full" />
    </div>
  );
}
