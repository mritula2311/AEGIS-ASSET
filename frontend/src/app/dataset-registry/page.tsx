"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { provenanceTone } from "@/lib/utils";
import { Upload } from "lucide-react";

export default function DatasetRegistryPage() {
  const { datasetId, setDatasetId } = useAegisGlobal();
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const listQ = useQuery({ queryKey: ["ds-reg-list"], queryFn: () => apiFetch("/api/v1/datasets") });
  const detailQ = useQuery({
    queryKey: ["ds-reg-detail", datasetId],
    queryFn: () => apiFetch(`/api/v1/datasets/${encodeURIComponent(datasetId)}`),
  });

  const uploadMut = useMutation({
    mutationFn: async () => {
      if (!uploadFile) throw new Error("Choose a .csv or .xlsx file first.");
      const fd = new FormData();
      fd.append("file", uploadFile);
      return apiFetch("/api/v1/datasets/upload", { method: "POST", body: fd });
    },
    onSuccess: (res) => {
      listQ.refetch();
      setDatasetId(res.dataset_id);
    },
  });

  const optMut = useMutation({
    mutationFn: (recordId: string) => apiFetch(`/api/v1/datasets/optional/${recordId}`, { method: "POST" }),
  });

  if (listQ.isLoading || detailQ.isLoading) return <LoadingPanel />;
  if (listQ.error) return <ErrorPanel error={listQ.error} />;

  return (
    <div className="space-y-5">
      <SectionHeader
        title="Dataset, Parameter & Provenance Registry"
        subtitle="MD5-verified canonical datasets, 11-column dynamic parameter registry, Open-Meteo UTC audit & secure CSV/XLSX ingestion"
      />

      {/* Upload Approved Dataset */}
      <div className="aegis-card flex flex-wrap items-center justify-between gap-3 p-4 text-xs">
        <div>
          <div className="font-display text-sm font-bold text-[#82C8E5]">Ingest Approved Site Telemetry (.csv / .xlsx, max 50 MB)</div>
          <div className="text-[#6D8196] dark:text-[#9EB0C2]">Validated via FastAPI multipart upload, canonicalizer & RBAC (`Reliability Engineer`+).</div>
        </div>
        <div className="flex items-center gap-2">
          <input type="file" accept=".csv,.xlsx" onChange={(e) => setUploadFile(e.target.files?.[0] || null)} className="text-xs" />
          <button
            type="button"
            disabled={!uploadFile || uploadMut.isPending}
            onClick={() => uploadMut.mutate()}
            className="inline-flex items-center gap-1 rounded bg-[#0047AB] text-white px-3 py-1.5 font-bold  hover:bg-[#00398A] disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5" /> {uploadMut.isPending ? "Normalizing..." : "Upload Dataset"}
          </button>
        </div>
      </div>
      {uploadMut.error && <ErrorPanel error={uploadMut.error} />}

      <DataTable
        data={listQ.data?.datasets || []}
        pageSize={8}
        exportName="aegis_datasets"
        columns={[
          { accessorKey: "id", header: "Dataset ID", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "name", header: "Name" },
          { accessorKey: "source_type", header: "Provenance", cell: (c) => <Badge tone={provenanceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "doi", header: "DOI" },
          { accessorKey: "license", header: "License" },
          { accessorKey: "row_count", header: "Rows" },
          { accessorKey: "start_timestamp", header: "Start", cell: (c) => String(c.getValue() || "").slice(0, 16) },
          { accessorKey: "end_timestamp", header: "End", cell: (c) => String(c.getValue() || "").slice(0, 16) },
        ]}
        onRowClick={(r) => setDatasetId(r.id)}
      />

      <SectionHeader title={`Dynamic Parameter Registry (${datasetId})`} />
      <DataTable
        data={detailQ.data?.parameter_registry || []}
        pageSize={12}
        exportName={`parameter_registry_${datasetId}`}
        columns={[
          { accessorKey: "parameter_name", header: "Parameter" },
          { accessorKey: "unit", header: "Unit" },
          { accessorKey: "availability", header: "Availability" },
          { accessorKey: "provenance", header: "Provenance", cell: (c) => <Badge tone={provenanceTone(String(c.getValue()))}>{String(c.getValue())}</Badge> },
          { accessorKey: "missing_data_pct", header: "Missing %" },
          { accessorKey: "transformation", header: "Transformation" },
          { accessorKey: "permitted_engineering_applications", header: "Permitted Applications" },
        ]}
      />

      {detailQ.data?.weather_alignment && (
        <div className="aegis-card p-4 text-xs">
          <div className="mb-1.5 font-display text-sm font-bold text-[#82C8E5]">Zenodo 17775544 Timestamp Alignment Audit</div>
          <pre className="overflow-auto rounded bg-navy-950 p-2 font-mono text-[11px]">{JSON.stringify(detailQ.data.weather_alignment, null, 2)}</pre>
        </div>
      )}

      <SectionHeader title="Optional External Benchmarks (Isolated in data/external/)" />
      <DataTable
        data={listQ.data?.optional_zenodo_catalog || []}
        pageSize={5}
        columns={[
          { accessorKey: "record_id", header: "Zenodo ID" },
          { accessorKey: "doi", header: "DOI" },
          { accessorKey: "name", header: "Dataset Title" },
          { accessorKey: "notes", header: "Isolation Policy" },
          {
            id: "fetch",
            header: "Inspect Metadata",
            cell: (c) => (
              <button
                type="button"
                onClick={() => optMut.mutate(c.row.original.record_id)}
                className="rounded border border-[#0047AB]/60 dark:border-[#82C8E5]/50 px-2 py-0.5 text-[11px] text-[#82C8E5] hover:bg-[#0047AB]/20"
              >
                Verify API
              </button>
            ),
          },
        ]}
      />
      {optMut.error && <ErrorPanel error={optMut.error} />}
      {optMut.data && <pre className="aegis-elevated max-h-56 overflow-auto p-3 font-mono text-[10px]">{JSON.stringify(optMut.data, null, 2)}</pre>}
    </div>
  );
}

