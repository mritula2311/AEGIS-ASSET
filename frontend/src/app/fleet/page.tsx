"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ColumnDef } from "@tanstack/react-table";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { evidenceTone, fmtNum, provenanceTone } from "@/lib/utils";
import { DataTable } from "@/components/tables/DataTable";
import { FleetMap } from "@/components/maps/FleetMap";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";

export default function AssetFleetPage() {
  const { setAssetId } = useAegisGlobal();
  const [typeFilter, setTypeFilter] = useState("ALL");
  const router = useRouter();

  const q = useQuery({
    queryKey: ["fleet-all", typeFilter],
    queryFn: () => apiFetch(`/api/v1/assets?asset_type=${encodeURIComponent(typeFilter)}&page_size=200`),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const { assets, coordinates_available, location_notice, module_summaries } = q.data;

  const cols: ColumnDef<any>[] = [
    { accessorKey: "asset_id", header: "Asset ID", cell: (c) => <span className="font-mono font-bold text-[#82C8E5]">{String(c.getValue())}</span> },
    { accessorKey: "asset_name", header: "Asset Name" },
    { accessorKey: "asset_type", header: "Asset Type", cell: (c) => <Badge tone="info">{String(c.getValue())}</Badge> },
    { accessorKey: "site_name", header: "Site / Benchmark" },
    { accessorKey: "manufacturer", header: "Manufacturer" },
    { accessorKey: "model_number", header: "Model" },
    { accessorKey: "configuration_status", header: "Config Status" },
    { accessorKey: "operational_status", header: "Op Status" },
    { accessorKey: "dataset_id", header: "Dataset", cell: (c) => <Badge tone={provenanceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
    { accessorKey: "model_availability", header: "Models" },
    { accessorKey: "rack_area_m2", header: "Rack (m²)", cell: (c) => fmtNum(c.getValue() as number, 1) },
    { accessorKey: "evidence_status", header: "Evidence Status", cell: (c) => <Badge tone={evidenceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
  ];

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Asset Fleet & Spatial Registry"
        subtitle="Multi-asset inventory with isolated asset-class contracts and verified geospatial mapping"
        right={
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1 text-xs"
          >
            <option value="ALL">All Asset Classes</option>
            <option value="PV_INVERTER">PV_INVERTER</option>
            <option value="POWER_TRANSFORMER">POWER_TRANSFORMER</option>
            <option value="BESS">BESS</option>
          </select>
        }
      />

      {/* Geographical Map (Honest missing-coordinate guard) */}
      <FleetMap
        assets={assets}
        coordinatesAvailable={coordinates_available}
        locationNotice={location_notice}
        onSelectAsset={(id) => {
          setAssetId(id);
          router.push(`/assets/${encodeURIComponent(id)}`);
        }}
      />

      <DataTable
        data={assets}
        columns={cols}
        searchPlaceholder="Search asset ID, site, dataset..."
        exportName="aegis_asset_fleet"
        onRowClick={(r) => {
          setAssetId(r.asset_id);
          router.push(`/assets/${encodeURIComponent(r.asset_id)}`);
        }}
      />

      <SectionHeader title="Independent Asset Module Contracts" subtitle="Each asset class enforces dedicated schemas and models without cross-contamination" />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {(module_summaries || []).map((m: any) => (
          <div key={m.asset_type} className="aegis-card p-4 text-xs">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm font-bold text-white">{m.asset_type}</span>
              <Badge tone={m.module_status === "ACTIVE_VALIDATED" ? "ok" : "warn"}>{m.module_status}</Badge>
            </div>
            <div className="mt-2 space-y-1 text-[#6D8196] dark:text-[#9EB0C2]">
              <div>Supported Signals: <strong className="text-slate-200">{m.signal_count}</strong></div>
              <div>Required Parameters: <strong className="text-slate-200">{m.parameter_count}</strong></div>
              <div>Registered Model Families: <strong className="text-slate-200">{m.model_count}</strong></div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

