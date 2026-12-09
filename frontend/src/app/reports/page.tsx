"use client";

import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiDownloadUrl, apiFetch } from "@/lib/api";
import { DataTable } from "@/components/tables/DataTable";
import { Badge, ErrorPanel, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { Download } from "lucide-react";

export default function ReportsExportsPage() {
  const [invId, setInvId] = useState("");
  const [repType, setRepType] = useState("Engineering Investigation Report");
  const [fmt, setFmt] = useState<"pdf" | "xlsx" | "csv" | "json">("pdf");

  const invQ = useQuery({ queryKey: ["rep-invs"], queryFn: () => apiFetch("/api/v1/investigations?limit=50") });
  const repQ = useQuery({ queryKey: ["reports-list"], queryFn: () => apiFetch("/api/v1/reports") });

  const genMut = useMutation({
    mutationFn: () =>
      apiFetch("/api/v1/reports/generate", {
        method: "POST",
        body: JSON.stringify({ investigation_id: activeInv, report_type: repType, format: fmt }),
      }),
    onSuccess: () => repQ.refetch(),
  });

  if (invQ.isLoading || repQ.isLoading) return <LoadingPanel />;
  if (invQ.error) return <ErrorPanel error={invQ.error} />;

  const invs: any[] = invQ.data?.investigations || [];
  const activeInv = invId || invs[0]?.id || "";
  const repTypes: string[] = repQ.data?.report_types || [];

  return (
    <div className="space-y-5">
      <SectionHeader title="Reporting & Traceable Exports" subtitle="Generate audited PDF, Excel (.xlsx), CSV & JSON engineering bundles backed by SQLite records" />

      <div className="aegis-card space-y-3 p-4 text-xs">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Investigation ID</label>
            <select value={activeInv} onChange={(e) => setInvId(e.target.value)} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5">
              {invs.map((i) => (
                <option key={i.id} value={i.id}>{i.id} · {i.asset_id}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Report Type</label>
            <select value={repType} onChange={(e) => setRepType(e.target.value)} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5">
              {repTypes.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-[11px] font-semibold text-[#6D8196] dark:text-[#9EB0C2]">Export Format</label>
            <select value={fmt} onChange={(e) => setFmt(e.target.value as any)} className="w-full rounded border border-[#6D8196]/45 bg-navy-950 px-2.5 py-1.5">
              <option value="pdf">PDF (ReportLab)</option>
              <option value="xlsx">Excel Workbook (.xlsx)</option>
              <option value="csv">CSV Summary</option>
              <option value="json">Structured JSON</option>
            </select>
          </div>
          <div className="flex items-end">
            <button
              type="button"
              disabled={!activeInv || genMut.isPending}
              onClick={() => genMut.mutate()}
              className="w-full rounded bg-[#0047AB] text-white py-1.5 font-bold  hover:bg-[#00398A] disabled:opacity-50"
            >
              {genMut.isPending ? "Generating..." : "Generate & Register Report"}
            </button>
          </div>
        </div>

        {genMut.error && <ErrorPanel error={genMut.error} />}
        {genMut.data && (
          <div className="space-y-3 rounded border border-emerald-500/40 bg-emerald-500/10 p-3">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-emerald-300">
                Generated `{genMut.data.report_id}` ({genMut.data.size_bytes.toLocaleString()} bytes)
              </span>
              <a
                href={apiDownloadUrl(genMut.data.download_url)}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 rounded bg-emerald-500 px-3 py-1 font-bold "
              >
                <Download className="h-3.5 w-3.5" /> Download {genMut.data.format.toUpperCase()}
              </a>
            </div>
            <details>
              <summary className="cursor-pointer font-semibold text-[#82C8E5]">Preview Report Payload</summary>
              <pre className="mt-2 max-h-60 overflow-auto rounded bg-navy-950 p-2 font-mono text-[10px]">
                {JSON.stringify(genMut.data.preview, null, 2)}
              </pre>
            </details>
          </div>
        )}
      </div>

      <SectionHeader title="Persisted Report Archive (SQLite `reports` Table)" />
      <DataTable
        data={repQ.data?.reports || []}
        pageSize={10}
        columns={[
          { accessorKey: "id", header: "Report ID", cell: (c) => <span className="font-mono text-[#82C8E5]">{String(c.getValue())}</span> },
          { accessorKey: "investigation_id", header: "Investigation ID" },
          { accessorKey: "report_type", header: "Type" },
          { accessorKey: "format", header: "Format", cell: (c) => <Badge tone="info">{String(c.getValue())}</Badge> },
          { accessorKey: "generated_by", header: "Generated By" },
          { accessorKey: "created_at", header: "Created UTC", cell: (c) => String(c.getValue() || "").slice(0, 19) },
          {
            id: "dl",
            header: "Download",
            cell: (c) => (
              <a href={apiDownloadUrl(`/api/v1/reports/${c.row.original.id}/download`)} className="text-[#0047AB] dark:text-[#82C8E5] underline">
                Download
              </a>
            ),
          },
        ]}
      />
    </div>
  );
}

