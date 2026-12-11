"use client";

import React, { useState } from "react";
import Link from "next/link";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";
import { ArrowRight, ChevronDown, ChevronUp, Sparkles } from "lucide-react";

function _cellWithProv(val: any, unit: string, prov: string, digits = 2) {
  if (val == null) {
    return <ProvenanceBadge provenance="UNAVAILABLE" />;
  }
  return (
    <div className="flex flex-col">
      <span className="font-semibold text-slate-900 dark:text-[#E8F1F8]">
        {fmtNum(Number(val), digits)} {unit}
      </span>
      <span className="text-[9px] font-semibold uppercase tracking-wide text-[#6D8196] dark:text-[#9EB0C2]">
        {prov}
      </span>
    </div>
  );
}

export function FleetIntelligenceSection({
  fleetData,
  resolution,
  onResolutionChange,
  onSelectAsset,
}: {
  fleetData: any;
  resolution: "hourly" | "daily" | "weekly" | "monthly";
  onResolutionChange: (r: "hourly" | "daily" | "weekly" | "monthly") => void;
  onSelectAsset?: (assetId: string) => void;
}) {
  const [showAllKpis, setShowAllKpis] = useState(true);
  if (!fleetData) return null;

  const kpis: any[] = fleetData.fleet_kpis || [];
  const visibleKpis = showAllKpis ? kpis : kpis.slice(0, 8);
  const comp: any[] = fleetData.comparison_table || [];
  const sevDist: any[] = fleetData.severity_distribution || [];
  const shapTop: any[] = fleetData.shap_summary?.global_importance || [];
  const fleetSeriesMap: Record<string, any[]> = fleetData.fleet_power_series_by_inv || {};
  const trendInvs = Object.keys(fleetSeriesMap);
  const trendTimes = trendInvs.length > 0 ? (fleetSeriesMap[trendInvs[0]] || []).map((b: any) => b.timestamp) : [];
  const prov = fleetData.provenance || "MEASURED";

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Fleet-Wide Inverter Intelligence (${comp.length} Registered Inverters)`}
        subtitle={`Window: ${fleetData.window || "Full Dataset"} · Dynamic Fleet KPIs, 23-Column Comparison Matrix & Severity Governance`}
        right={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="text-[#6D8196] dark:text-[#9EB0C2]">
              Fleet Trend:
              <select
                value={resolution}
                onChange={(e) => onResolutionChange(e.target.value as any)}
                aria-label="Fleet Comparison Time Resolution"
                className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
              >
                <option value="hourly">Hourly</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </label>
            <button
              type="button"
              onClick={() => setShowAllKpis((v) => !v)}
              className="inline-flex items-center gap-1 rounded border border-[#6D8196]/45 px-2.5 py-1 font-semibold text-slate-700 hover:border-[#0047AB] dark:text-[#CBD5E1]"
            >
              {showAllKpis ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
              {showAllKpis ? "Compact KPIs (8)" : `All Fleet KPIs (${kpis.length})`}
            </button>
            <Link
              href="/shap-explainability"
              className="inline-flex items-center gap-1 rounded bg-[#0047AB] px-2.5 py-1 font-semibold text-white hover:bg-[#00398A]"
            >
              <Sparkles className="h-3.5 w-3.5" />
              SHAP &amp; Counterfactuals
            </Link>
          </div>
        }
      />

      {/* Section 3.A: Fleet-Level KPI Cards */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
        {visibleKpis.map((k: any) => (
          <div key={k.key} className="aegis-card flex flex-col justify-between gap-1.5 p-3" title={k.definition}>
            <div className="flex items-start justify-between gap-1.5">
              <span className="text-[10px] font-semibold uppercase tracking-wider text-[#6D8196] dark:text-[#9EB0C2]">
                {k.label}
              </span>
              <ProvenanceBadge provenance={k.provenance || "UNKNOWN"} />
            </div>
            <div
              className={
                String(k.display || "").length > 15
                  ? "font-display text-sm font-bold break-words text-slate-900 dark:text-[#E8F1F8]"
                  : "font-display text-lg font-bold text-slate-900 dark:text-[#E8F1F8]"
              }
            >
              {k.display}
            </div>
            <div className="flex items-center justify-between text-[10px] text-[#6D8196] dark:text-[#9EB0C2]">
              <span className="truncate">{k.delta}</span>
              <span className="shrink-0 font-mono">Fleet</span>
            </div>
          </div>
        ))}
      </div>

      {/* Section 3.B: 23-Column Sortable & Searchable Fleet Comparison Table */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-display text-sm font-bold text-slate-900 dark:text-[#E8F1F8]">
            Fleet Inverter Comparison Matrix (All {comp.length} Inverters · Measured / Derived / Predicted / Unavailable Tagged)
          </h3>
          <span className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
            Click column headers to sort · Filter by ID/status · Open any row for full unit drill-down
          </span>
        </div>
        <DataTable
          data={comp}
          pageSize={10}
          searchPlaceholder="Filter inverter ID, severity, operating status, or RUL..."
          exportName={`aegis_fleet_comparison_${fleetData.dataset_id}`}
          columns={[
            {
              accessorKey: "asset_id",
              header: "Asset ID",
              cell: (c) => (
                <Link
                  href={`/assets/${encodeURIComponent(String(c.getValue()))}`}
                  onClick={() => onSelectAsset?.(String(c.getValue()))}
                  className="inline-flex items-center gap-1 font-mono font-bold text-[#0047AB] hover:underline dark:text-[#82C8E5]"
                >
                  {String(c.getValue())}
                  <ArrowRight className="h-3 w-3" />
                </Link>
              ),
            },
            { accessorKey: "asset_type", header: "Asset Type" },
            {
              accessorKey: "operating_status",
              header: "Operating Status",
              cell: (c) => (
                <Badge tone={String(c.getValue()).includes("Derat") ? "warn" : "ok"}>
                  {String(c.getValue())}
                </Badge>
              ),
            },
            {
              accessorKey: "severity_tier",
              header: "Severity Tier",
              cell: (c) => {
                const tier = String(c.getValue());
                const tone = tier === "Critical" ? "crit" : tier === "Warning" || tier === "Watch" ? "warn" : "ok";
                return <Badge tone={tone}>{tier} ({fmtNum((c.row.original as any).severity_score, 1)})</Badge>;
              },
            },
            {
              accessorKey: "actual_active_power_kw",
              header: "Actual Active P",
              cell: (c) => _cellWithProv(c.getValue(), "kW", (c.row.original as any).field_provenance?.actual_active_power_kw || prov),
            },
            {
              accessorKey: "expected_active_power_kw",
              header: "Expected Active P",
              cell: (c) => _cellWithProv(c.getValue(), "kW", (c.row.original as any).field_provenance?.expected_active_power_kw || "DERIVED"),
            },
            {
              accessorKey: "reactive_power_kvar",
              header: "Reactive Q",
              cell: (c) => _cellWithProv(c.getValue(), "kVAR", (c.row.original as any).field_provenance?.reactive_power_kvar || "UNAVAILABLE"),
            },
            {
              accessorKey: "apparent_power_kva",
              header: "Apparent S",
              cell: (c) => _cellWithProv(c.getValue(), "kVA", (c.row.original as any).field_provenance?.apparent_power_kva || "UNAVAILABLE"),
            },
            {
              accessorKey: "conversion_efficiency_pct",
              header: "Efficiency η",
              cell: (c) => _cellWithProv(c.getValue(), "%", (c.row.original as any).field_provenance?.conversion_efficiency_pct || "UNAVAILABLE"),
            },
            {
              accessorKey: "derating_pct",
              header: "Derating %",
              cell: (c) => _cellWithProv(c.getValue(), "%", (c.row.original as any).field_provenance?.derating_pct || "DERIVED"),
            },
            {
              accessorKey: "estimated_power_loss_kw",
              header: "Power Loss",
              cell: (c) => _cellWithProv(c.getValue(), "kW", "DERIVED"),
            },
            {
              accessorKey: "ambient_temp_c",
              header: "Ambient Ta",
              cell: (c) => _cellWithProv(c.getValue(), "°C", (c.row.original as any).field_provenance?.ambient_temp_c || prov),
            },
            {
              accessorKey: "igbt_temp_c",
              header: "IGBT Tj",
              cell: (c) => _cellWithProv(c.getValue(), "°C", (c.row.original as any).field_provenance?.igbt_temp_c || "UNAVAILABLE"),
            },
            {
              accessorKey: "temp_rise_c",
              header: "ΔTj-a Rise",
              cell: (c) => _cellWithProv(c.getValue(), "°C", (c.row.original as any).field_provenance?.igbt_temp_c || "UNAVAILABLE"),
            },
            { accessorKey: "anomaly_count", header: "Anomalies" },
            {
              accessorKey: "persistent_anomaly_status",
              header: "Persistent Status",
              cell: (c) => (
                <Badge tone={String(c.getValue()).includes("ACTIVE") ? "warn" : "ok"}>
                  {String(c.getValue())} ({(c.row.original as any).persistent_anomaly_count ?? 0})
                </Badge>
              ),
            },
            { accessorKey: "data_quality_status", header: "Data Quality" },
            { accessorKey: "model_prediction_status", header: "Prediction Status" },
            { accessorKey: "health_assessment", header: "Health State" },
            { accessorKey: "ageing_assessment", header: "Ageing Status" },
            {
              accessorKey: "rul_assessment_status",
              header: "RUL Status",
              cell: (c) => (
                <div className="flex items-center gap-1">
                  <ProvenanceBadge provenance={(c.row.original as any).field_provenance?.rul_assessment_status || "INSUFFICIENT_EVIDENCE"} />
                  <span className="max-w-[140px] truncate text-[10px]" title={String(c.getValue())}>{String(c.getValue())}</span>
                </div>
              ),
            },
            { accessorKey: "last_observation", header: "Last Obs (UTC)" },
            { accessorKey: "evidence_confidence", header: "Evidence Confidence" },
          ]}
        />
      </div>

      {/* Section 3.C: Fleet Comparison Charts Grid */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <EChart
          title="1. Fleet Inverter Severity Distribution"
          subtitle="Governed threshold tiers across registered inverters"
          provenance="DERIVED"
          height={250}
          option={{
            tooltip: { trigger: "item" },
            xAxis: { type: "category", data: sevDist.map((s) => s.tier) },
            yAxis: { type: "value", name: "Inverters", minInterval: 1 },
            series: [
              {
                name: "Inverter Count",
                type: "bar",
                data: sevDist.map((s) => ({
                  value: s.count,
                  itemStyle: {
                    color:
                      s.tier === "Critical"
                        ? "#B91C1C"
                        : s.tier === "Warning"
                        ? "#D97706"
                        : s.tier === "Watch"
                        ? "#0047AB"
                        : s.tier === "Insufficient"
                        ? "#6D8196"
                        : "#0F766E",
                  },
                })),
              },
            ],
          }}
        />

        <EChart
          title="2. Actual vs Expected Active Power & Derating Power Loss by Inverter"
          subtitle="Fleet power generation capacity comparison"
          provenance={prov}
          height={250}
          option={{
            legend: { top: 2 },
            xAxis: { type: "category", data: comp.map((r) => r.asset_id) },
            yAxis: { type: "value", name: "Power (kW)" },
            series: [
              { name: "Actual AC (kW)", type: "bar", itemStyle: { color: "#0047AB" }, data: comp.map((r) => r.actual_active_power_kw) },
              { name: "Expected AC (kW)", type: "bar", itemStyle: { color: "#0F766E" }, data: comp.map((r) => r.expected_active_power_kw) },
              { name: "Loss (kW)", type: "bar", itemStyle: { color: "#B91C1C" }, data: comp.map((r) => r.estimated_power_loss_kw) },
            ],
          }}
        />

        <EChart
          title="3. Fleet Derating % & Prediction Error (MAE %) Comparison"
          subtitle="Compares observed mean daytime derating (%) with out-of-sample chronological forecast MAE"
          provenance="DERIVED + PREDICTED"
          height={250}
          option={{
            legend: { top: 2 },
            xAxis: { type: "category", data: comp.map((r) => r.asset_id) },
            yAxis: { type: "value", name: "%" },
            series: [
              { name: "Mean Derating (%)", type: "bar", itemStyle: { color: "#D97706" }, data: comp.map((r) => r.derating_pct) },
              { name: "Forecast MAE (%)", type: "bar", itemStyle: { color: "#7C3AED" }, data: comp.map((r) => r.prediction_confidence_mae_pct) },
            ],
          }}
        />

        <EChart
          title="4. Anomaly Frequency & Persistent Anomaly Comparison by Inverter"
          subtitle="Total scanned events vs sustained persistent abnormalities requiring investigation"
          provenance="DERIVED"
          height={250}
          option={{
            legend: { top: 2 },
            xAxis: { type: "category", data: comp.map((r) => r.asset_id) },
            yAxis: { type: "value", name: "Events", minInterval: 1 },
            series: [
              { name: "All Anomaly Events", type: "bar", itemStyle: { color: "#6D8196" }, data: comp.map((r) => r.anomaly_count) },
              { name: "Persistent Anomalies", type: "bar", itemStyle: { color: "#B91C1C" }, data: comp.map((r) => r.persistent_anomaly_count) },
            ],
          }}
        />

        {trendTimes.length > 0 && (
          <EChart
            title={`5. Fleet Multi-Resolution AC Power Trend (${resolution.toUpperCase()})`}
            subtitle="Server-side UTC bucket aggregation without interpolation"
            provenance={prov}
            height={260}
            option={{
              legend: { top: 2, type: "scroll" },
              xAxis: { type: "category", data: trendTimes },
              yAxis: { type: "value", name: "Mean AC Power (kW)" },
              dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
              series: trendInvs.map((inv, i) => ({
                name: inv,
                type: "line",
                showSymbol: false,
                itemStyle: { color: AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length] },
                data: (fleetSeriesMap[inv] || []).map((b: any) => b.mean),
              })),
            }}
          />
        )}

        {shapTop.length > 0 && (
          <EChart
            title={`6. Fleet SHAP Global Feature Contributions (${fleetData.shap_summary?.explainer_family || "TreeExplainer"})`}
            subtitle={`Model: ${fleetData.shap_summary?.model_id} · Predictive attribution (open SHAP workspace for Waterfall & Counterfactuals)`}
            provenance="PREDICTED"
            height={260}
            option={{
              xAxis: { type: "value", name: "Mean |SHAP|" },
              yAxis: {
                type: "category",
                data: [...shapTop].reverse().map((r: any) => r.display_name),
                axisLabel: { fontSize: 10 },
              },
              series: [
                {
                  name: "Mean |SHAP|",
                  type: "bar",
                  data: [...shapTop].reverse().map((r: any, idx: number) => ({
                    value: r.mean_abs_shap,
                    itemStyle: { color: AEGIS_CHART_PALETTE[idx % AEGIS_CHART_PALETTE.length] },
                  })),
                },
              ],
            }}
          />
        )}
      </div>
    </div>
  );
}

