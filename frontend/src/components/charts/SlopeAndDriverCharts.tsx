"use client";

import React, { useState } from "react";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { Badge, ProvenanceBadge } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

type DriverTarget = "derating_pct" | "efficiency_pct" | "power_loss_kw";

export function SlopeEfficiencyAndDriverGrid({
  ranks,
  simRanks,
  titlePrefix = "",
  maxSlopeBars = 12,
}: {
  ranks: any;
  simRanks?: any;
  titlePrefix?: string;
  maxSlopeBars?: number;
}) {
  const [driverTarget, setDriverTarget] = useState<DriverTarget>("derating_pct");
  const prefix = titlePrefix ? `${titlePrefix} · ` : "";

  // 1. Sorted Graph Slope / Avg Efficiency Ranking (simulated fallback when measured DC efficiency absent)
  const measuredSlopeEffRows: any[] = (ranks?.normalized_slope_ratio_ranking || []).filter(
    (r: any) => r.slope_over_avg_eff != null
  );
  const simSlopeEffRows: any[] = (simRanks?.normalized_slope_ratio_ranking || []).filter(
    (r: any) => r.slope_over_avg_eff != null
  );
  const activeSlopeEffRows: any[] =
    measuredSlopeEffRows.length > 0 ? measuredSlopeEffRows : simSlopeEffRows;
  const isSlopeEffSim = measuredSlopeEffRows.length === 0 && simSlopeEffRows.length > 0;
  const displaySlopeRows = activeSlopeEffRows.slice(0, maxSlopeBars);

  // 2. Effect of Active Power (P), Reactive Power (Q), Site/Ambient Temp (Ta), IGBT Temp (Tj)
  const measuredDriverRows: any[] = ranks?.driver_effects?.by_target?.[driverTarget] || [];
  const simDriverRows: any[] = simRanks?.driver_effects?.by_target?.[driverTarget] || [];
  const mergedDriverRows: any[] = [
    "ac_power_kw",
    "reactive_power_kvar",
    "ambient_temp_c",
    "junction_temp_c",
  ]
    .map((drvKey) => {
      const mRow = measuredDriverRows.find((r) => r.driver === drvKey && r.supported);
      if (mRow) return { ...mRow, is_sim_fill: false };
      const sRow = simDriverRows.find((r) => r.driver === drvKey && r.supported);
      if (sRow) return { ...sRow, is_sim_fill: true, provenance: "SIMULATED" };
      const raw = measuredDriverRows.find((r) => r.driver === drvKey);
      return raw ? { ...raw, is_sim_fill: false } : null;
    })
    .filter(Boolean)
    .sort((a: any, b: any) => (b.abs_effect || 0) - (a.abs_effect || 0));

  const hasAnySimDriver = mergedDriverRows.some(
    (r: any) => r.is_sim_fill || r.provenance === "SIMULATED"
  );
  const targetLabel =
    driverTarget === "derating_pct"
      ? "Derating (%)"
      : driverTarget === "efficiency_pct"
      ? "Conversion Efficiency (%)"
      : "Power Loss (kW)";

  if (displaySlopeRows.length === 0 && mergedDriverRows.length === 0) {
    return null;
  }

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
      {displaySlopeRows.length > 0 && (
        <EChart
          title={`${prefix}Sorted Graph Slope / Avg Efficiency Ranking${isSlopeEffSim ? " (SIMULATED PREVIEW)" : ""}`}
          subtitle={
            isSlopeEffSim
              ? "Sorted descending by |Slope / Avg Efficiency (%)| via synthetic_pv_benchmark (DC bus η unavailable on public SCADA)"
              : "Sorted descending by |Elapsed-Time OLS Slope ÷ Average Conversion Efficiency (%)| across inverter signals"
          }
          footerNote="Maintains exact graph slopes normalized by each inverter's average conversion efficiency (η̄) so thermal, power & derating drifts are magnitude-ranked consistently."
          provenance={isSlopeEffSim ? "SIMULATED" : "DERIVED"}
          height={330}
          option={{
            tooltip: {
              trigger: "axis",
              axisPointer: { type: "shadow" },
              formatter: (params: any) => {
                const p = Array.isArray(params) ? params[0] : params;
                const row = [...displaySlopeRows].reverse()[p.dataIndex];
                if (!row) return "";
                return `${row.label}<br/>Slope / Avg η: <b>${row.slope_over_avg_eff}</b><br/>Raw Slope: <b>${row.slope} ${row.slope_unit}</b><br/>Avg η: <b>${row.avg_efficiency_pct}%</b><br/>Norm: <b>${row.normalized_slope_pct_per_day}%/day</b>`;
              },
            },
            xAxis: {
              type: "value",
              name: "Slope / Avg η (unit/day per %)",
              nameLocation: "middle",
              nameGap: 26,
            },
            yAxis: {
              type: "category",
              data: [...displaySlopeRows]
                .reverse()
                .map((r: any) => `${r.label} (η=${r.avg_efficiency_pct}%)`),
              axisLabel: { fontSize: 10 },
            },
            series: [
              {
                name: "Slope / Avg Efficiency",
                type: "bar",
                label: {
                  show: true,
                  position: "right",
                  formatter: (p: any) => fmtNum(p.value, 4),
                  fontSize: 10,
                },
                data: [...displaySlopeRows].reverse().map((r: any, idx: number) => ({
                  value: r.slope_over_avg_eff,
                  itemStyle: {
                    color:
                      r.slope_over_avg_eff < 0
                        ? "#B91C1C"
                        : isSlopeEffSim
                        ? "#7C3AED"
                        : AEGIS_CHART_PALETTE[idx % AEGIS_CHART_PALETTE.length],
                  },
                })),
              },
            ],
          }}
        />
      )}

      {mergedDriverRows.length > 0 && (
        <div className="aegis-card flex flex-col gap-3 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h4 className="text-sm font-semibold text-slate-900 dark:text-[#E8F1F8]">
                {prefix}Effect of Active Power, Reactive Power, Site Temp &amp; IGBT Temp
              </h4>
              <p className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                Sorted horizontal effect magnitude (|Standardized OLS β| &amp; Pearson r) · Missing Q / Tj channels filled via Simulated Preview
              </p>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <select
                value={driverTarget}
                onChange={(e) => setDriverTarget(e.target.value as DriverTarget)}
                aria-label={`${prefix}Driver Effect Target`}
                className="rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
              >
                <option value="derating_pct">Target: Derating (%)</option>
                <option value="efficiency_pct">Target: Efficiency (%)</option>
                <option value="power_loss_kw">Target: Power Loss (kW)</option>
              </select>
              <ProvenanceBadge provenance={hasAnySimDriver ? "SIMULATED" : "DERIVED"} />
            </div>
          </div>

          <EChart
            title={`${prefix}Sorted Driver Impact on ${targetLabel}`}
            subtitle="Violet bars = SIMULATED PREVIEW (synthetic_pv_benchmark) · Navy/Teal bars = Measured/Derived public telemetry"
            footerNote="Standardized OLS β compares a 1-SD shift in Active Power P, Reactive Power Q, Site Temp Ta & IGBT Temp Tj on a unified dimensionless scale."
            provenance={hasAnySimDriver ? "SIMULATED" : "DERIVED"}
            height={250}
            option={{
              tooltip: {
                trigger: "axis",
                axisPointer: { type: "shadow" },
                formatter: (params: any) => {
                  const p = Array.isArray(params) ? params[0] : params;
                  const row = [...mergedDriverRows].reverse()[p.dataIndex];
                  if (!row) return "";
                  return `${row.driver_label} (${row.is_sim_fill ? "SIMULATED PREVIEW" : row.provenance})<br/>Standardized β: <b>${row.standardized_beta}</b><br/>Pearson r: <b>${row.pearson_r}</b> (p=${row.p_value})<br/>Sensitivity ΔY/ΔX: <b>${row.marginal_sensitivity} / ${row.driver_unit}</b>`;
                },
              },
              legend: { top: 2 },
              xAxis: {
                type: "value",
                name: "Effect Magnitude (β / r)",
                nameLocation: "middle",
                nameGap: 24,
              },
              yAxis: {
                type: "category",
                data: [...mergedDriverRows]
                  .reverse()
                  .map((r: any) => `${r.driver_label}${r.is_sim_fill ? " [SIM]" : ""}`),
                axisLabel: { fontSize: 10 },
              },
              series: [
                {
                  name: "Standardized OLS β",
                  type: "bar",
                  data: [...mergedDriverRows].reverse().map((r: any) => ({
                    value: r.standardized_beta ?? 0,
                    itemStyle: {
                      color: r.is_sim_fill
                        ? "#7C3AED"
                        : (r.standardized_beta ?? 0) >= 0
                        ? "#0047AB"
                        : "#D97706",
                    },
                  })),
                },
                {
                  name: "Pearson r",
                  type: "bar",
                  itemStyle: { color: "#0F766E" },
                  data: [...mergedDriverRows].reverse().map((r: any) => r.pearson_r ?? 0),
                },
              ],
            }}
          />

          <div className="grid grid-cols-2 gap-2 text-[11px] sm:grid-cols-4">
            {mergedDriverRows.map((d: any) => (
              <div key={d.driver} className="rounded border border-[#6D8196]/25 p-2">
                <div className="flex items-center justify-between gap-1 font-semibold text-slate-800 dark:text-[#E8F1F8]">
                  <span className="truncate">{d.driver_label}</span>
                  <Badge tone={d.is_sim_fill ? "warn" : "ok"}>
                    {d.is_sim_fill ? "SIM" : "PUB"}
                  </Badge>
                </div>
                <div className="mt-1 text-[#6D8196] dark:text-[#9EB0C2]">
                  β={fmtNum(d.standardized_beta, 3)} · r={fmtNum(d.pearson_r, 3)} · Δ=
                  {fmtNum(d.marginal_sensitivity, 4)}/{d.driver_unit}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

