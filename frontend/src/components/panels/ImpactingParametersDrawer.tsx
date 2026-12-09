"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { Badge, ProvenanceBadge } from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";
import { AlertTriangle, CheckCircle2, Info, Sliders, X } from "lucide-react";

export function ImpactingParametersDrawer() {
  const {
    datasetId,
    assetCategory,
    assetId,
    impactingDrawerOpen,
    setImpactingDrawerOpen,
    impactingTarget,
  } = useAegisGlobal();

  const qs = new URLSearchParams({
    dataset_id: datasetId,
    asset_category: assetCategory,
    target_metric: impactingTarget,
  });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);

  const q = useQuery({
    queryKey: ["v4-impacting", datasetId, assetCategory, assetId, impactingTarget],
    queryFn: () => apiFetch(`/api/v1/v4/impacting-parameters?${qs.toString()}`),
    enabled: impactingDrawerOpen,
  });

  if (!impactingDrawerOpen) return null;

  const d = q.data || {};
  const params: any[] = d.parameters || [];
  const why = d.why_this_prediction || {};

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/50 backdrop-blur-[1px]">
      <aside className="flex h-full w-full max-w-2xl flex-col border-l border-[#6D8196]/45 bg-white text-slate-900 shadow-2xl dark:bg-[#0B111A] dark:text-[#E8F1F8]">
        <div className="flex items-center justify-between border-b border-[#6D8196]/35 px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-[#0047AB] dark:text-[#82C8E5]" />
            <div>
              <h2 className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">
                Impacting Parameters &amp; Prediction Explainability
              </h2>
              <p className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                Target: <span className="font-semibold">{d.target_metric || impactingTarget}</span> · Asset:{" "}
                <span className="font-semibold">{d.asset_id || assetId}</span> ({d.asset_category || assetCategory})
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setImpactingDrawerOpen(false)}
            aria-label="Close Impacting Parameters Drawer"
            className="rounded border border-[#6D8196]/40 p-1 hover:border-[#82C8E5]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5 text-xs">
          {q.isLoading && <div className="text-[#6D8196]">Computing parameter influences &amp; provenance...</div>}
          {q.error && <div className="text-red-500">Failed to load impacting parameters.</div>}

          {!q.isLoading && !q.error && (
            <>
              {/* Why This Prediction Panel */}
              <div className="aegis-card space-y-2.5 p-4">
                <div className="flex items-center justify-between">
                  <div className="font-display text-xs font-bold uppercase tracking-wider text-[#0047AB] dark:text-[#82C8E5]">
                    Why This Prediction / Assessment?
                  </div>
                  <Badge tone="info">{why.model_id || "Deterministic Physics"}</Badge>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div>
                    <span className="font-semibold text-[#6D8196]">Model &amp; Version:</span>{" "}
                    <span className="font-mono">{why.model_id} ({why.model_version || "v1"})</span>
                  </div>
                  <div>
                    <span className="font-semibold text-[#6D8196]">Input Window:</span> {why.input_window || "N/A"}
                  </div>
                  <div className="sm:col-span-2">
                    <span className="font-semibold text-[#6D8196]">Features Actually Used:</span>{" "}
                    {(why.features_used || []).join(", ") || "None"}
                  </div>
                  <div className="sm:col-span-2">
                    <span className="font-semibold text-[#6D8196]">Missing / Withheld Inputs:</span>{" "}
                    <span className="text-amber-700 dark:text-amber-300">
                      {(why.missing_or_imputed || []).join("; ") || "None missing"}
                    </span>
                  </div>
                  <div>
                    <span className="font-semibold text-[#6D8196]">Uncertainty:</span> {why.prediction_uncertainty}
                  </div>
                  <div>
                    <span className="font-semibold text-[#6D8196]">OOD Status:</span>{" "}
                    <Badge tone={String(why.ood_status || "").includes("DRIFT") ? "warn" : "info"}>
                      {why.ood_status || "IN_DOMAIN"}
                    </Badge>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2 border-t border-[#6D8196]/25 pt-2.5 sm:grid-cols-2">
                  <div>
                    <div className="mb-1 flex items-center gap-1 font-semibold text-teal-700 dark:text-teal-300">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Supporting Evidence
                    </div>
                    <ul className="list-disc space-y-0.5 pl-4 opacity-90">
                      {(why.supporting_evidence || []).map((s: string, i: number) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <div className="mb-1 flex items-center gap-1 font-semibold text-amber-700 dark:text-amber-300">
                      <AlertTriangle className="h-3.5 w-3.5" /> Contradicting / Limiting Evidence
                    </div>
                    <ul className="list-disc space-y-0.5 pl-4 opacity-90">
                      {(why.contradicting_evidence || []).map((s: string, i: number) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>

              {/* Parameter Influence Table separating Physical vs Statistical vs Causal */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <div className="font-display text-xs font-bold uppercase tracking-wider text-[#0047AB] dark:text-[#82C8E5]">
                    Physical, Statistical &amp; Missing Parameters ({params.length})
                  </div>
                  <span className="inline-flex items-center gap-1 text-[10px] text-[#6D8196]">
                    <Info className="h-3 w-3" /> Physical laws &amp; statistical model associations separated
                  </span>
                </div>

                <div className="space-y-2">
                  {params.map((p: any, idx: number) => (
                    <div key={`${p.parameter_name}-${idx}`} className="aegis-card p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-bold text-[#0047AB] dark:text-[#82C8E5]">
                            {p.parameter_name}
                          </span>
                          <ProvenanceBadge provenance={p.provenance} />
                          <Badge tone={p.missing_input_status === "PRESENT" ? "ok" : "crit"}>
                            {p.missing_input_status}
                          </Badge>
                        </div>
                        <div className="font-semibold">
                          {p.observed_value != null ? `${fmtNum(p.observed_value, 3)} ${p.unit}` : `WITHHELD (${p.unit})`}
                        </div>
                      </div>

                      <p className="mt-1.5 text-[11px] leading-relaxed text-slate-700 dark:text-slate-300">
                        {p.physical_relationship}
                      </p>

                      <div className="mt-2 flex flex-wrap items-center gap-3 text-[10px] text-[#6D8196] dark:text-[#9EB0C2]">
                        <span>
                          <strong>Basis:</strong> {p.relationship_type}
                        </span>
                        <span>
                          <strong>Influence:</strong> {fmtNum(p.model_influence, 3)} ({p.direction_of_influence})
                        </span>
                        <span>
                          <strong>Evidence:</strong> {p.evidence_status}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </aside>
    </div>
  );
}

