"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone, fmtNum, provenanceTone } from "@/lib/utils";

export default function DeratingAnalysisPage() {
  const { datasetId, assetId, dateStart, dateEnd } = useAegisGlobal();
  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (dateStart) qs.set("date_start", dateStart);
  if (dateEnd) qs.set("date_end", dateEnd);

  const q = useQuery({
    queryKey: ["derating-ws", datasetId, assetId, dateStart, dateEnd],
    queryFn: () => apiFetch(`/api/v1/analytics/derating?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel label="Running expected-power derating detection & mechanism discrimination..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data;
  const der = d.derating_summary || {};
  const pred = d.prediction || {};
  const pol = d.threshold_policy || {};
  const ts: any[] = d.timeseries || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Derating Detection & Prediction Engine · ${d.selected_inverter}`}
        subtitle={`Reference: ${der.expected_power_model || "Unavailable"} · Formula: Derating (%) = ((Expected AC - Actual AC) / Expected AC) × 100`}
        right={<Badge tone={provenanceTone(d.provenance)}>{d.provenance}</Badge>}
      />

      {!der.supported ? (
        <AlertBanner tone="crit" title="Derating Calculation Blocked" message={der.reason || "Missing required expected-power signals."} />
      ) : (
        <AlertBanner
          tone={der.operating_status === "Normal" ? "info" : "warn"}
          title={`Operating Condition: ${der.operating_status} (Policy v${der.threshold_policy_version})`}
          message={`${der.expected_power_reason} Daytime comparable floor: Expected AC >= ${pol.min_expected_power_kw?.value ?? 2.0} kW; Suspected >= ${pol.derating_suspected_pct?.value ?? 8.0}%, Confirmed >= ${pol.derating_confirmed_pct?.value ?? 15.0}% across >= ${pol.min_consecutive_intervals?.value ?? 3} consecutive intervals.`}
        />
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <KpiCard label="Operating Status" value={der.operating_status || "Insufficient Evidence"} foot={`${fmtNum(der.comparable_intervals, 0)} comparable intervals`} tone={der.operating_status === "Normal" ? "ok" : "warn"} />
        <KpiCard
          label="Latest Derating %"
          value={der.latest_derating_pct == null ? "N/A" : der.latest_derating_pct <= 0 ? `0.0% (${Math.abs(der.latest_derating_pct).toFixed(1)}% excess)` : `${fmtNum(der.latest_derating_pct, 2)}%`}
          foot={der.latest_comparable_timestamp ? String(der.latest_comparable_timestamp).slice(0, 16) : "No daytime point"}
        />
        <KpiCard label="Sustained Events" value={der.event_count ?? 0} foot={`Active dur: ${der.active_condition_duration_min ?? 0} min`} tone={(der.event_count ?? 0) > 0 ? "warn" : "ok"} />
        <KpiCard label="Cumulative Loss" value={`${fmtNum(der.total_event_energy_loss_kwh, 1)} kWh`} foot="Across detected episodes" />
        <KpiCard
          label="Next-Step Forecast"
          value={pred.supported ? `${fmtNum(pred.predicted_derating_pct, 2)}%` : "Unavailable"}
          foot={pred.supported ? `90% PI [${pred.prediction_interval_90_pct?.[0]}, ${pred.prediction_interval_90_pct?.[1]}]% · MAE ${pred.chronological_mae_pct}%` : pred.reason || "Insufficient history"}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <EChart
          title="Actual AC Power vs Expected AC Output (kW)"
          provenance={der.expected_power_provenance || "MODEL_ESTIMATE"}
          height={300}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: timestamps },
            yAxis: { type: "value", name: "kW" },
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              { name: "Actual AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: ts.map((r) => r.ac_power_kw) },
              { name: "Expected AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: ts.map((r) => r.expected_ac_kw) },
            ],
          }}
        />
        <EChart
          title="Derating Percentage & Estimated Power Loss"
          provenance="DERIVED_FROM_MEASURED"
          height={300}
          option={{
            legend: { top: 4 },
            xAxis: { type: "category", data: timestamps },
            yAxis: [{ type: "value", name: "Derate %" }, { type: "value", name: "Loss kW", min: 0 }],
            dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
            series: [
              { name: "Derating (%)", type: "line", showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 2 }, data: ts.map((r) => r.derating_pct) },
              { name: "Power Loss (kW)", type: "line", yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C", width: 1.8 }, areaStyle: { color: "rgba(185, 28, 28, 0.16)" }, data: ts.map((r) => (r.power_loss_kw != null && r.power_loss_kw > 0 ? r.power_loss_kw : 0)) },
            ],
          }}
        />
      </div>

      {pred.supported && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <EChart
            title={`Chronological Derating Forecast (${pred.model_id})`}
            provenance={pred.provenance}
            height={280}
            option={{
              legend: { top: 4 },
              xAxis: { type: "category", data: (pred.predicted_vs_observed_trace || []).map((r: any) => String(r.timestamp).slice(0, 16)) },
              yAxis: { type: "value", name: "Derate %" },
              series: [
                { name: "Observed", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: (pred.predicted_vs_observed_trace || []).map((r: any) => r.observed_derating_pct) },
                { name: "Predicted", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: (pred.predicted_vs_observed_trace || []).map((r: any) => r.predicted_derating_pct) },
              ],
            }}
          />
          <div className="aegis-card space-y-2 p-4 text-xs">
            <div className="font-display text-sm font-bold text-[#82C8E5]">Forecast Validation & Uncertainty Disclosure</div>
            <div><strong className="text-slate-300">Model & Version:</strong> <span className="font-mono">{pred.model_id}</span> ({pred.model_version})</div>
            <div><strong className="text-slate-300">Horizon:</strong> {pred.prediction_horizon}</div>
            <div><strong className="text-slate-300">Validation Protocol:</strong> {pred.validation_protocol}</div>
            <div><strong className="text-slate-300">Chronological Accuracy:</strong> MAE = {pred.chronological_mae_pct}% · R² = {pred.chronological_r2} · 90% Conformal Half-Width = ±{pred.uncertainty_half_width_pct}%</div>
            <div><strong className="text-slate-300">Applicable Conditions:</strong> {pred.applicable_conditions}</div>
            <div className="text-amber-300"><strong>Known Limitations:</strong> {pred.limitations}</div>
            <div className="pt-1">
              <strong className="text-slate-300">Top Influencing Features:</strong>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {(pred.top_influencing_features || []).map((f: any) => (
                  <Badge key={f.parameter} tone="info">{f.parameter}: r={f.correlation}</Badge>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      <SectionHeader
        title="Sustained Derating Events & Mechanism Discrimination"
        subtitle="Separates thermal derating, DC-side limits, AC clipping, grid limits, curtailment, low irradiance & sensor faults — returns FURTHER_INVESTIGATION_REQUIRED when unresolvable"
      />
      <DataTable
        data={der.events || []}
        pageSize={10}
        exportName={`aegis_derating_events_${datasetId}`}
        columns={[
          { accessorKey: "event_id", header: "Event", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "inverter_id", header: "Inverter" },
          { accessorKey: "start", header: "Start", cell: (c) => String(c.getValue()).slice(0, 16) },
          { accessorKey: "end", header: "End", cell: (c) => String(c.getValue()).slice(0, 16) },
          { accessorKey: "duration_minutes", header: "Duration (min)" },
          { accessorKey: "mean_derating_pct", header: "Avg Derate %", cell: (c) => `${c.getValue()}%` },
          { accessorKey: "mean_power_loss_kw", header: "Loss (kW)" },
          { accessorKey: "thermal_status", header: "Thermal Status" },
          { accessorKey: "mechanism", header: "Discriminated Mechanism", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "likely_contributors", header: "Likely Contributors" },
        ]}
      />
    </div>
  );
}

