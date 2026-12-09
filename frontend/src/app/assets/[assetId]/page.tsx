"use client";

import React from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { EChart } from "@/components/charts/EChart";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone, fmtNum, provenanceTone } from "@/lib/utils";

export default function AssetDetailPage() {
  const params = useParams<{ assetId: string }>();
  const router = useRouter();
  const assetId = decodeURIComponent(params.assetId || "INV-1");

  const q = useQuery({
    queryKey: ["asset-detail", assetId],
    queryFn: () => apiFetch(`/api/v1/assets/${encodeURIComponent(assetId)}`),
  });

  const dsId = q.data?.asset?.dataset_id || "zenodo_17775544";
  const pQ = useQuery({
    queryKey: ["asset-params", dsId, assetId],
    queryFn: () => apiFetch(`/api/v1/analytics/parameters?dataset_id=${encodeURIComponent(dsId)}&asset_id=${encodeURIComponent(assetId)}`),
    enabled: Boolean(q.data?.asset?.id),
  });

  if (q.isLoading) return <LoadingPanel label={`Loading Asset Intelligence workspace for ${assetId}...`} />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const { asset, configuration, parameter_health, derating_summary, applicability, model_executions, investigations, reports } = q.data;
  const der = derating_summary || {};
  const ts: any[] = pQ.data?.timeseries || [];
  const timestamps = ts.map((r) => String(r.timestamp || "").slice(0, 16));

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`Asset Intelligence · ${asset.id}`}
        subtitle={`${asset.name} (${asset.asset_type}) · Derating Status: ${der.operating_status || "Pending"} · Expected Ref: ${der.expected_power_model || "Unavailable"}`}
        right={
          <div className="flex flex-wrap gap-2">
            <Link href="/derating" className="rounded border border-[#6D8196]/45 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:border-[#82C8E5]">
              Derating Workspace
            </Link>
            <button
              type="button"
              onClick={() => router.push(`/investigations?asset=${encodeURIComponent(asset.id)}&dataset=${encodeURIComponent(dsId)}`)}
              className="rounded bg-[#0047AB] text-white px-3 py-1.5 text-xs font-bold  hover:bg-[#00398A]"
            >
              Launch Investigation on {asset.id}
            </button>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <KpiCard label="Operating Condition" value={der.operating_status || "Pending"} foot={`${der.event_count ?? 0} derating episodes`} tone={der.operating_status === "Normal" ? "ok" : "warn"} />
        <KpiCard label="Rack Area" value={configuration?.rack_area_m2 ? `${fmtNum(configuration.rack_area_m2, 1)} m²` : "Unconfigured"} foot="Array aperture" />
        <KpiCard label="Rated Power" value={configuration?.rated_power_kw ? `${configuration.rated_power_kw} kW` : "Unconfigured"} foot="Nameplate rating" />
        <KpiCard label="R_th (j-c)" value={configuration?.rth_jc_c_per_kw ? `${configuration.rth_jc_c_per_kw} °C/kW` : "ABSENT"} foot="Thermal datasheet param" tone={configuration?.rth_jc_c_per_kw ? "ok" : "warn"} />
        <KpiCard label="Investigations" value={(investigations || []).length} foot={`${(reports || []).length} exported reports`} />
      </div>

      {/* Section 1 — Inverter Operating Parameters */}
      <SectionHeader
        title="Section 1 — Inverter Operating Parameters & Provenance Classification"
        subtitle="Strict honesty: unavailable signals display NOT AVAILABLE — REQUIRED INPUT NOT PRESENT; estimates and synthetic proxies are explicitly tagged"
        right={<Link href="/parameters" className="text-xs text-[#82C8E5] underline">Full Multi-Axis Monitor →</Link>}
      />
      <DataTable
        data={parameter_health?.parameters || []}
        pageSize={16}
        exportName={`aegis_parameters_${asset.id}`}
        columns={[
          { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold text-slate-100">{String(c.getValue())}</span> },
          { accessorKey: "latest_value", header: "Latest", cell: (c) => (c.getValue() == null ? "—" : fmtNum(c.getValue() as number, 3)) },
          { accessorKey: "unit", header: "Unit" },
          { accessorKey: "timestamp", header: "Timestamp", cell: (c) => <span className="font-mono text-[11px]">{c.getValue() ? String(c.getValue()).slice(0, 16) : "—"}</span> },
          {
            accessorKey: "measurement_classification",
            header: "Classification",
            cell: (c) => {
              const s = String(c.getValue());
              return <Badge tone={s.includes("NOT AVAILABLE") ? "crit" : s.includes("SYNTHETIC") ? "warn" : "ok"}>{s}</Badge>;
            },
          },
          { accessorKey: "operating_range", header: "Operating Range" },
          { accessorKey: "trend", header: "Trend" },
          { accessorKey: "alert_status", header: "Alert" },
          { accessorKey: "model_dependencies", header: "Model Dependencies" },
        ]}
      />

      {/* Section 2 — Parameter Monitoring Graphs */}
      {ts.length > 0 && (
        <>
          <SectionHeader title="Section 2 — Parameter Monitoring Time-Series" />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <EChart
              title="Actual vs Expected AC Power & Irradiance"
              provenance={dsId}
              height={290}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: timestamps },
                yAxis: [{ type: "value", name: "kW" }, { type: "value", name: "W/m²" }],
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "Actual AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#0047AB" }, lineStyle: { color: "#0047AB", width: 2 }, data: ts.map((r) => r.ac_power_kw) },
                  { name: "Expected AC (kW)", type: "line", showSymbol: false, itemStyle: { color: "#D97706" }, lineStyle: { color: "#D97706", type: "dashed", width: 2 }, data: ts.map((r) => r.expected_ac_kw) },
                  { name: "Irradiance (W/m²)", type: "line", yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#82C8E5" }, lineStyle: { color: "#82C8E5", opacity: 0.75 }, data: ts.map((r) => r.irradiance_wm2) },
                ],
              }}
            />
            <EChart
              title="Derating Percentage (%) & Ambient / Thermal Trajectory"
              provenance={dsId}
              height={290}
              option={{
                legend: { top: 4 },
                xAxis: { type: "category", data: timestamps },
                yAxis: [{ type: "value", name: "Derate %" }, { type: "value", name: "°C" }],
                dataZoom: [{ type: "inside" }, { type: "slider", height: 14 }],
                series: [
                  { name: "Derating (%)", type: "line" as const, showSymbol: false, itemStyle: { color: "#0F766E" }, lineStyle: { color: "#0F766E", width: 2 }, data: ts.map((r) => r.derating_pct) },
                  ...(ts.some((r) => r.junction_temp_c != null) ? [{ name: "IGBT Tj (°C)", type: "line" as const, yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#B91C1C" }, lineStyle: { color: "#B91C1C" }, data: ts.map((r) => r.junction_temp_c) }] : []),
                  { name: "Ambient (°C)", type: "line" as const, yAxisIndex: 1, showSymbol: false, itemStyle: { color: "#82C8E5" }, lineStyle: { color: "#82C8E5" }, data: ts.map((r) => r.ambient_temp_c) },
                ],
              }}
            />
          </div>
        </>
      )}

      <SectionHeader title="AEGMO Model Family Applicability" />
      <DataTable
        data={applicability || []}
        pageSize={10}
        columns={[
          { accessorKey: "display_name", header: "Model Family" },
          { accessorKey: "category", header: "Domain" },
          { accessorKey: "applicability_status", header: "Status", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "reason", header: "Reason / Evidence Gap" },
        ]}
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <div>
          <SectionHeader title="Investigation History" />
          <DataTable
            data={investigations || []}
            pageSize={6}
            columns={[
              { accessorKey: "id", header: "ID", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
              { accessorKey: "evidence_status", header: "Evidence", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
              { accessorKey: "status", header: "Status" },
            ]}
            onRowClick={(r) => router.push(`/investigations?id=${encodeURIComponent(r.id)}`)}
          />
        </div>
        <div>
          <SectionHeader title="Recent Model Executions" />
          <DataTable
            data={model_executions || []}
            pageSize={6}
            columns={[
              { accessorKey: "model_id", header: "Model ID" },
              { accessorKey: "applicable", header: "Executed", cell: (c) => (c.getValue() ? <Badge tone="ok">YES</Badge> : <Badge tone="crit">BLOCKED</Badge>) },
              { accessorKey: "runtime_ms", header: "Runtime (ms)" },
            ]}
          />
        </div>
      </div>
    </div>
  );
}
