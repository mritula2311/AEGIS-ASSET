"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { DataTable } from "@/components/tables/DataTable";
import { FleetMap } from "@/components/maps/FleetMap";
import { AlertBanner, Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { useAegisGlobal } from "@/lib/store";

export default function SiteOverviewPage() {
  const { setSiteFilter, setAssetCategory } = useAegisGlobal();
  const q = useQuery({
    queryKey: ["v4-sites"],
    queryFn: () => apiFetch("/api/v1/v4/portfolio-context"),
  });

  if (q.isLoading) return <LoadingPanel label="Loading site inventory and geospatial verification..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const sites: any[] = q.data?.sites || [];
  const assets: any[] = q.data?.assets || [];
  const verifiedCount = sites.filter((s) => s.coordinates_verified).length;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Site Overview & Verified Geospatial Portfolio"
        subtitle="Dynamically grouped by site metadata; missing GPS coordinates are never fabricated"
        right={<Badge tone={verifiedCount > 0 ? "ok" : "warn"}>{verifiedCount} Verified Locations</Badge>}
      />

      <AlertBanner
        tone={verifiedCount > 0 ? "info" : "warn"}
        title="Geospatial Honesty Guard (Section 14)"
        message={q.data?.location_notice || "Sites lacking verified GPS coordinates explicitly report LOCATION_UNAVAILABLE_NOT_FABRICATED rather than inventing site coordinates."}
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <KpiCard label="Registered Sites / Archives" value={sites.length} foot="Discovered dynamically from metadata" tone="info" />
        <KpiCard label="Total Tracked Assets" value={assets.length} foot="PV Inverters · Transformers · BESS" tone="ok" />
        <KpiCard label="Verified Coordinates" value={`${verifiedCount} / ${sites.length}`} foot="Zero inferred map pins" tone={verifiedCount > 0 ? "ok" : "warn"} />
      </div>

      <FleetMap
        assets={assets}
        coordinatesAvailable={Boolean(q.data?.coordinates_available)}
        locationNotice={q.data?.location_notice}
        onSelectAsset={() => {}}
      />

      <SectionHeader title="Site Inventory Breakdown" />
      <DataTable
        data={sites}
        pageSize={12}
        exportName="aegis_site_overview"
        columns={[
          { accessorKey: "site_name", header: "Site / Archive", cell: (c) => <span className="font-semibold text-[#0047AB] dark:text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "asset_count", header: "Assets" },
          { accessorKey: "asset_categories", header: "Asset Categories", cell: (c) => ((c.getValue() as string[]) || []).join(", ") },
          { accessorKey: "datasets", header: "Linked Datasets", cell: (c) => ((c.getValue() as string[]) || []).join(", ") },
          { accessorKey: "location_status", header: "Geospatial Status", cell: (c) => <Badge tone={String(c.getValue()) === "VERIFIED" ? "ok" : "warn"}>{String(c.getValue())}</Badge> },
          {
            id: "act",
            header: "Explore",
            cell: (c) => (
              <Link
                href="/"
                onClick={() => {
                  const row = c.row.original as any;
                  setSiteFilter(row.site_name);
                  if (row.asset_categories?.length === 1) setAssetCategory(row.asset_categories[0]);
                }}
                className="font-semibold text-[#0047AB] underline dark:text-[#82C8E5]"
              >
                Filter Overview →
              </Link>
            ),
          },
        ]}
      />
    </div>
  );
}

