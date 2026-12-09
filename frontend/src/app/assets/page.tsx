"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { Badge, ErrorPanel, KpiCard, LoadingPanel, SectionHeader } from "@/components/ui/primitives";
import { evidenceTone, fmtNum } from "@/lib/utils";
import { ArrowRight } from "lucide-react";

export default function AssetsIndexPage() {
  const { datasetId } = useAegisGlobal();
  const q = useQuery({
    queryKey: ["assets-index", datasetId],
    queryFn: () => apiFetch(`/api/v1/assets?dataset_id=${encodeURIComponent(datasetId)}&page_size=100`),
  });

  if (q.isLoading) return <LoadingPanel />;
  if (q.error) return <ErrorPanel error={q.error} />;

  return (
    <div className="space-y-4">
      <SectionHeader
        title="Asset Intelligence Directory"
        subtitle={`Inspect signals, configuration parameters, AEGMO model applicability & execution history for dataset ${datasetId}`}
      />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        {(q.data.assets || []).map((a: any) => (
          <div key={a.asset_id} className="aegis-card flex flex-col justify-between p-4 text-xs">
            <div>
              <div className="flex items-center justify-between">
                <span className="font-mono text-base font-bold text-[#82C8E5]">{a.asset_id}</span>
                <Badge tone={evidenceTone(a.evidence_status)}>{a.evidence_status}</Badge>
              </div>
              <div className="mt-1 text-slate-300">{a.asset_name} · {a.asset_type}</div>
              <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                <div>Rack Area: <strong className="text-slate-200">{fmtNum(a.rack_area_m2, 1)} m²</strong></div>
                <div>Models: <strong className="text-slate-200">{a.model_availability}</strong></div>
                <div>Risk Tier: <strong className="text-slate-200">{a.risk_tier}</strong></div>
                <div>Config: <strong className="text-slate-200">{a.configuration_status}</strong></div>
              </div>
            </div>
            <Link
              href={`/assets/${encodeURIComponent(a.asset_id)}`}
              className="mt-4 inline-flex items-center justify-center gap-1 rounded bg-[#0047AB]/20 py-1.5 font-semibold text-[#82C8E5] hover:bg-[#0047AB]/35"
            >
              Open Asset Intelligence <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        ))}
      </div>
    </div>
  );
}

