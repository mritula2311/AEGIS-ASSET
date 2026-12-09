"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, ProvenanceBadge, SectionHeader } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";

const REGIME_COLORS: Record<string, string> = {
  "Low Irradiance / Ramp": "#6D8196",
  "Moderate Cloudy Regime": "#82C8E5",
  "High Irradiance Nominal": "#0047AB",
  "Peak Thermal Stress": "#B91C1C",
};

export default function FaultAndAnomalyAnalysisPage() {
  const { datasetId, assetId } = useAegisGlobal();
  const [classFilter, setClassFilter] = useState("ALL");

  const behQ = useQuery({
    queryKey: ["beh-fault", datasetId],
    queryFn: () => apiFetch(`/api/v1/multi-asset/behaviour-discovery?dataset_id=${encodeURIComponent(datasetId)}`),
  });

  const alQ = useQuery({
    queryKey: ["alerts-fault", datasetId, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/alerts?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
  });

  const hubQ = useQuery({
    queryKey: ["anomaly-hub", datasetId, assetId],
    queryFn: () =>
      apiFetch(
        `/api/v1/v4/analytics-hub?dataset_id=${encodeURIComponent(datasetId)}${assetId && assetId !== "All Assets" ? `&asset_id=${encodeURIComponent(assetId)}` : ""}`
      ),
  });

  if (behQ.isLoading || alQ.isLoading) return <LoadingPanel label="Analyzing operating regimes, contextual residuals & active alerts..." />;
  if (behQ.error) return <ErrorPanel error={behQ.error} />;

  const beh = behQ.data || {};
  const regimes: any[] = beh.regimes || [];
  const scatter: any[] = beh.scatter_points || [];
  const alerts: any[] = alQ.data?.alerts || [];
  const anom = hubQ.data?.persistent_anomalies || {};
  const anomEvents: any[] = anom.events || [];
  const taxCounts: Record<string, number> = anom.taxonomy_counts || {};
  const filteredEvents = classFilter === "ALL" ? anomEvents : anomEvents.filter((e) => e.event_class === classFilter);

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Fault, Anomaly & Operating-Regime Analysis"
        subtitle="Separates benign meteorological operating-mode variation from persistent physical fault or degradation alerts"
        right={<ProvenanceBadge provenance={datasetId === "synthetic_pv_benchmark" ? "SIMULATED" : "MEASURED"} />}
      />

      <AlertBanner
        tone="info"
        title="Context-Conditioned Attribution Policy"
        message="Unfamiliar or transient regimes (low irradiance, cloud ramps) trigger regime clustering rather than permanent degradation alarms unless corroborated across comparable windows and CPDU quality gates."
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Discovered Operating Regimes" value={regimes.length} foot={beh.method || "KMeans k=4"} tone="info" />
        <KpiCard label="Daytime Samples Evaluated" value={fmtNum(beh.daytime_samples, 0)} foot="Comparable irradiance >= 50 W/m2" tone="ok" />
        <KpiCard label="Active Engineering Alerts" value={alerts.filter((a) => a.lifecycle === "ACTIVE").length} foot={`${alerts.length} total raised`} tone={alerts.some((a) => a.lifecycle === "ACTIVE") ? "warn" : "ok"} />
        <KpiCard label="Peer Inverters Compared" value={(beh.inverter_comparison || []).length} foot="Fleet cross-comparison" tone="info" />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <EChart
          title="Daytime Operating Regimes (Irradiance vs AC Power)"
          provenance="DERIVED"
          height={310}
          option={{
            legend: { type: "scroll", data: regimes.map((r) => r.regime), top: 2 },
            grid: { left: 56, right: 22, top: 50, bottom: 48, containLabel: true },
            xAxis: { type: "value", name: "Irradiance (W/m²)", nameLocation: "middle", nameGap: 26 },
            yAxis: { type: "value", name: "AC Power (kW)" },
            series: regimes.map((r) => ({
              name: r.regime,
              type: "scatter",
              symbolSize: 6,
              itemStyle: { color: REGIME_COLORS[r.regime] || "#0047AB", opacity: 0.8 },
              data: scatter.filter((p) => p.regime === r.regime).map((p) => [p.irradiance_wm2, p.ac_power_kw]),
            })),
          }}
        />

        <div className="aegis-card p-4">
          <SectionHeader title="Regime Breakdown" />
          <DataTable
            data={regimes}
            pageSize={6}
            columns={[
              { accessorKey: "regime", header: "Regime" },
              { accessorKey: "share_pct", header: "Share (%)", cell: (c) => `${fmtNum(c.getValue() as number, 1)}%` },
              { accessorKey: "mean_irradiance_wm2", header: "Mean POA (W/m²)" },
              { accessorKey: "mean_ac_power_kw", header: "Mean AC (kW)" },
            ]}
          />
        </div>
      </div>

      <SectionHeader title="Anomaly & Engineering Alert Queue" />
      <DataTable
        data={alerts}
        pageSize={10}
        exportName={`aegis_fault_alerts_${datasetId}`}
        columns={[
          { accessorKey: "category", header: "Category", cell: (c) => <Badge tone="warn">{String(c.getValue())}</Badge> },
          { accessorKey: "severity", header: "Severity" },
          { accessorKey: "lifecycle", header: "Lifecycle" },
          { accessorKey: "title", header: "Finding" },
          { accessorKey: "recommended_action", header: "Recommended Engineer Action" },
        ]}
      />

      {/* Section 9: 8-Class Persistent Change & Anomaly Intelligence */}
      <SectionHeader
        title="8-Class Persistent Change & Anomaly Taxonomy"
        subtitle={anom.provenance_note || "Distinguishes transient outliers, EWMA drift, CUSUM regime shifts, degradation patterns & flatline DQ faults"}
        right={
          <label className="text-xs text-[#6D8196] dark:text-[#9EB0C2]">
            Filter Class:{" "}
            <select
              value={classFilter}
              onChange={(e) => setClassFilter(e.target.value)}
              aria-label="Filter Anomaly Taxonomy Class"
              className="ml-1 rounded border border-[#6D8196]/45 bg-transparent px-2 py-1 text-xs font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
            >
              <option value="ALL">ALL CLASSES ({anomEvents.length})</option>
              {[
                "SINGLE_POINT_OUTLIER",
                "SHORT_DURATION_ANOMALY",
                "REPEATED_ANOMALY",
                "PERSISTENT_ABNORMAL_CONDITION",
                "SUDDEN_REGIME_CHANGE",
                "GRADUAL_TREND_CHANGE",
                "POSSIBLE_DEGRADATION_PATTERN",
                "SENSOR_FAULT_OR_DQ_ISSUE",
              ].map((cls) => (
                <option key={cls} value={cls}>{cls} ({taxCounts[cls] || 0})</option>
              ))}
            </select>
          </label>
        }
      />

      {Object.keys(taxCounts).length > 0 && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <EChart
            title="8-Class Persistent Anomaly & Drift Event Frequency"
            subtitle={`Total ${anomEvents.length} classified windows across ${datasetId} using MAD (z>3.5), CUSUM step & EWMA drift`}
            footerNote="Single-point spikes do not escalate without persistence or repeated recurrence; persistent/degradation classes set requires_investigation = YES."
            provenance={anom.synthetic_flag ? "SIMULATED" : "DERIVED"}
            height={280}
            option={{
              xAxis: { type: "value", name: "Detected Windows", nameLocation: "middle", nameGap: 26 },
              yAxis: { type: "category", data: Object.keys(taxCounts).reverse(), axisLabel: { fontSize: 10 } },
              series: [
                {
                  name: "Event Count",
                  type: "bar",
                  data: Object.entries(taxCounts).reverse().map(([k, v], i) => ({
                    value: v,
                    itemStyle: { color: k.includes("PERSISTENT") || k.includes("DEGRADATION") ? "#B91C1C" : AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length] },
                  })),
                },
              ],
            }}
          />

          <EChart
            title="Anomaly Distribution by Telemetry Channel & Escalation Priority"
            subtitle="Separates electrical output anomalies from meteorological shifts and flatline sensor DQ faults"
            footerNote="Multi-channel corroboration reduces false alarms caused by passing cloud transients."
            provenance={anom.synthetic_flag ? "SIMULATED" : "DERIVED"}
            height={280}
            option={{
              xAxis: { type: "category", data: Array.from(new Set(anomEvents.map((e) => e.parameter))), name: "Telemetry Channel", nameLocation: "middle", nameGap: 24 },
              yAxis: { type: "value", name: "Events" },
              series: [
                {
                  name: "Detected Events",
                  type: "bar",
                  data: Array.from(new Set(anomEvents.map((e) => e.parameter))).map((sig, i) => ({
                    value: anomEvents.filter((e) => e.parameter === sig).length,
                    itemStyle: { color: AEGIS_CHART_PALETTE[i % AEGIS_CHART_PALETTE.length] },
                  })),
                },
              ],
            }}
          />
        </div>
      )}

      <DataTable
        data={filteredEvents}
        pageSize={10}
        exportName={`aegis_8class_anomalies_${datasetId}`}
        columns={[
          { accessorKey: "event_class", header: "Class", cell: (c) => <Badge tone={String(c.getValue()).includes("PERSISTENT") || String(c.getValue()).includes("DEGRADATION") ? "crit" : "warn"}>{String(c.getValue())}</Badge> },
          { accessorKey: "asset_id", header: "Asset" },
          { accessorKey: "parameter", header: "Signal" },
          { accessorKey: "start_time", header: "Start", cell: (c) => String(c.getValue()).slice(0, 16) },
          { accessorKey: "duration_minutes", header: "Dur (min)" },
          { accessorKey: "baseline", header: "Baseline" },
          { accessorKey: "deviation_magnitude", header: "Max Dev" },
          { accessorKey: "persistence_status", header: "Persistence" },
          { accessorKey: "requires_investigation", header: "Investigate?", cell: (c) => (c.getValue() ? "YES" : "Monitor") },
        ]}
      />
    </div>
  );
}

