"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/api";
import { useAegisGlobal } from "@/lib/store";
import { AEGIS_CHART_PALETTE, EChart } from "@/components/charts/EChart";
import { HeatmapChart } from "@/components/charts/AnalyticsHelpers";
import { DataTable } from "@/components/tables/DataTable";
import {
  AlertBanner,
  Badge,
  ErrorPanel,
  KpiCard,
  LoadingPanel,
  ProvenanceBadge,
  SectionHeader,
} from "@/components/ui/primitives";
import { fmtNum } from "@/lib/utils";
import { ShieldAlert, Sparkles } from "lucide-react";

export default function ShapExplainabilityPage() {
  const { datasetId, assetId } = useAegisGlobal();
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [selectedSampleIdx, setSelectedSampleIdx] = useState<string>("");
  const [selectedDepFeature, setSelectedDepFeature] = useState<string>("");

  const qs = new URLSearchParams({ dataset_id: datasetId });
  if (assetId && assetId !== "All Assets") qs.set("asset_id", assetId);
  if (selectedModel) qs.set("model_id", selectedModel);
  if (selectedSampleIdx !== "") qs.set("sample_index", selectedSampleIdx);

  const q = useQuery({
    queryKey: ["shap-explain", datasetId, assetId, selectedModel, selectedSampleIdx],
    queryFn: () => apiFetch(`/api/v1/v4/shap-explainability?${qs.toString()}`),
  });

  if (q.isLoading) return <LoadingPanel label="Computing compatibility-checked SHAP feature attributions & constrained counterfactuals..." />;
  if (q.error) return <ErrorPanel error={q.error} />;

  const d = q.data || {};
  const sh = d.shap || {};
  const supported = Boolean(d.supported && sh.supported);
  const availModels: any[] = d.available_models || [];
  const globalImp: any[] = sh.global_importance || [];
  const beeswarm: any[] = sh.beeswarm_points || [];
  const waterfall: any[] = sh.local_waterfall || [];
  const dependence: any[] = sh.dependence || [];
  const paramRels: any[] = sh.parameter_relationships || [];
  const demonstrations: any[] = sh.demonstrations || [];
  const counterfactuals: any[] = d.counterfactuals || [];
  const priorities: any[] = d.investigation_priorities || [];
  const loc = sh.local_sample || {};
  const topAnom = d.top_anomaly;
  const activeDep = dependence.find((dep) => dep.feature === selectedDepFeature) || dependence[0] || null;

  // Beeswarm feature index order (most important at top -> reverse for ECharts Y category)
  const beeFeatures = [...globalImp.slice(0, 8)].reverse().map((r) => r.display_name);
  const beeData = beeswarm.map((b) => {
    const yIdx = beeFeatures.indexOf(b.display_name);
    const jitter = ((Math.abs(Math.sin(b.feature_value * 13.3 + b.shap_value * 7.1)) - 0.5) * 0.42);
    return {
      value: [b.shap_value, yIdx + jitter, b.feature_norm, b.feature_value],
      itemStyle: {
        color:
          b.feature_norm >= 0.67
            ? "#B91C1C"
            : b.feature_norm >= 0.33
            ? "#D97706"
            : "#0047AB",
        opacity: 0.78,
      },
    };
  });

  return (
    <div className="space-y-5">
      <SectionHeader
        title="SHAP Explainability & Anomaly-to-Parameter Investigation"
        subtitle={`Model-compatible attribution (${sh.explainer_family || "Checked"}) · Dataset: ${datasetId} · Asset: ${d.asset_id || assetId}`}
        right={
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={selectedModel || sh.model_id || ""}
              onChange={(e) => setSelectedModel(e.target.value)}
              aria-label="SHAP Model Selector"
              className="rounded border border-[#6D8196]/45 bg-transparent px-2.5 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
            >
              {availModels.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.id} ({m.status})
                </option>
              ))}
            </select>
            <ProvenanceBadge provenance={sh.provenance || "PREDICTED"} />
          </div>
        }
      />

      <AlertBanner
        tone="warn"
        title="Mandatory Non-Causality & Decision-Support Guardrail (Section 8.C)"
        message={
          d.non_causality_notice ||
          "SHAP explains predictive model behavior rather than proving physical hardware causality. Counterfactuals respect physical operating bounds and require human engineer verification; automated setpoint changes are strictly prohibited."
        }
      />

      {!supported ? (
        <AlertBanner
          tone="crit"
          title="SHAP Explanation Withheld for Selected Artifact"
          message={d.reason || "Selected model artifact is incompatible, deprecated, or lacks valid observations."}
        />
      ) : (
        <>
          {/* Summary Strip */}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <KpiCard
              label="Explainer Family"
              value={sh.explainer_family || "TreeExplainer"}
              foot={sh.model_id || "Verified Artifact"}
              tone="info"
            />
            <KpiCard
              label="Target Event Output"
              value={`${fmtNum(loc.predicted_value, 2)} ${sh.target_unit || "kW"}`}
              foot={`Base ${fmtNum(sh.base_value, 2)} · Obs ${loc.observed_value != null ? fmtNum(loc.observed_value, 2) : "—"}`}
              tone="ok"
            />
            <KpiCard
              label="Additive SHAP Check"
              value={`${fmtNum(loc.shap_sum_check, 2)} ${sh.target_unit || "kW"}`}
              foot={`Window: ${loc.timestamp || "Latest"}`}
              tone="info"
            />
            <KpiCard
              label="Anomaly Events Scanned"
              value={d.anomaly_summary?.total_events ?? 0}
              foot={topAnom ? `${topAnom.event_class} on ${topAnom.parameter}` : "No persistent anomaly open"}
              tone={(d.anomaly_summary?.total_events ?? 0) > 0 ? "warn" : "ok"}
            />
            <KpiCard
              label="Counterfactuals Tested"
              value={counterfactuals.length}
              foot={`${counterfactuals.filter((c) => c.controllable).length} controllable · ${counterfactuals.filter((c) => !c.controllable).length} context`}
              tone="info"
            />
          </div>

          {/* Detected Anomaly Card + Equations + Confounding Checks */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <div className="aegis-card space-y-2 p-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">
                  <ShieldAlert className="h-4 w-4" />
                  Detected Anomaly Context &amp; Provenance
                </span>
                <Badge tone={topAnom ? "warn" : "ok"}>{topAnom ? topAnom.severity : "NOMINAL"}</Badge>
              </div>
              {topAnom ? (
                <div className="grid grid-cols-2 gap-2 pt-1 text-[11px]">
                  <div>Asset: <strong>{topAnom.asset_id}</strong></div>
                  <div>Signal: <strong>{topAnom.parameter}</strong></div>
                  <div>Class: <strong>{topAnom.event_class}</strong></div>
                  <div>Method: <strong>{topAnom.method}</strong></div>
                  <div>Baseline / Peak Dev: <strong>{topAnom.baseline} / {topAnom.deviation_magnitude}</strong></div>
                  <div>Persistence: <strong>{topAnom.persistence_status}</strong></div>
                </div>
              ) : (
                <p className="text-[#6D8196]">No high-severity persistent anomaly triggered; local explanation inspects peak residual interval.</p>
              )}
              {(d.confounding_warnings || []).length > 0 && (
                <div className="mt-2 rounded border border-amber-500/40 bg-amber-500/10 p-2 text-[11px] text-amber-800 dark:text-amber-200">
                  <strong>Confounding &amp; Collinearity Warnings:</strong>
                  <ul className="mt-1 list-disc pl-4">
                    {d.confounding_warnings.map((w: string, i: number) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <div className="aegis-card space-y-2 p-4 text-xs">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-1.5 font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">
                  <Sparkles className="h-4 w-4" />
                  Verified Physical Equations &amp; Constraints
                </span>
                <ProvenanceBadge provenance="PUBLISHED_REFERENCE" />
              </div>
              <div className="space-y-1 font-mono text-[11px]">
                {(d.engineering_equations || []).map((eq: string, idx: number) => (
                  <div key={idx} className="rounded bg-slate-100 px-2 py-1 dark:bg-[#0B111A]">{eq}</div>
                ))}
              </div>
              {(sh.limitations || []).length > 0 && (
                <p className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                  <strong>Model / Explainer Notes:</strong> {sh.limitations.join(" ")}
                </p>
              )}
            </div>
          </div>

          {/* Interactive Real Operating Demonstrations Bar */}
          {demonstrations.length > 0 && (
            <div className="aegis-card space-y-2.5 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">
                    Interactive SHAP Operating-State Demonstrations (Real Evaluated Intervals)
                  </h3>
                  <p className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                    Select any real operating regime below to inspect local SHAP waterfall attribution, active parameter contributions &amp; bounded counterfactuals
                  </p>
                </div>
                <span className="font-mono text-[11px] text-[#6D8196]">Active Sample #{loc.sample_index ?? 0}</span>
              </div>
              <div className="grid grid-cols-1 gap-2 md:grid-cols-3 xl:grid-cols-5">
                {demonstrations.map((demo) => {
                  const isActive = Number(loc.sample_index) === Number(demo.sample_index);
                  return (
                    <button
                      key={demo.id}
                      type="button"
                      onClick={() => setSelectedSampleIdx(String(demo.sample_index))}
                      className={
                        isActive
                          ? "flex flex-col items-start gap-1 rounded border-2 border-[#0047AB] bg-[#0047AB]/15 p-2.5 text-left dark:border-[#82C8E5]"
                          : "flex flex-col items-start gap-1 rounded border border-[#6D8196]/35 p-2.5 text-left hover:border-[#0047AB]/60"
                      }
                    >
                      <span className="font-semibold text-slate-900 dark:text-[#E8F1F8]">{demo.label}</span>
                      <span className="font-mono text-[10px] text-[#6D8196] dark:text-[#9EB0C2]">
                        {demo.inverter_id} · {demo.timestamp || `idx ${demo.sample_index}`}
                      </span>
                      <div className="text-[10px]">
                        Pred: <strong>{fmtNum(demo.predicted_value, 2)}</strong> {sh.target_unit}
                        {demo.observed_value != null && ` · Obs: ${fmtNum(demo.observed_value, 2)}`}
                      </div>
                      <div className="text-[10px] text-teal-700 dark:text-teal-300">+ {demo.top_positive_driver}</div>
                      <div className="text-[10px] text-rose-700 dark:text-rose-300">− {demo.top_negative_driver}</div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Core SHAP Plots Row 1: Global Bar + Beeswarm Summary */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <EChart
              title={`Global SHAP Feature Importance (Mean |SHAP|, ${sh.explainer_family})`}
              subtitle={`Model: ${sh.model_id} · Target: ${sh.target} (${sh.target_unit}) · Samples: n=${sh.sample_count}`}
              footerNote="Navy = controllable operating parameter; Slate = uncontrollable meteorological/time context; Amber/Violet = Simulated."
              provenance={sh.provenance}
              height={320}
              option={{
                tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
                xAxis: { type: "value", name: `Mean |SHAP| (${sh.target_unit})`, nameLocation: "middle", nameGap: 26 },
                yAxis: {
                  type: "category",
                  data: [...globalImp].reverse().map((r) => `${r.display_name}${r.controllable ? " [CTRL]" : ""}`),
                  axisLabel: { fontSize: 10 },
                },
                series: [
                  {
                    name: "Mean |SHAP|",
                    type: "bar",
                    data: [...globalImp].reverse().map((r) => ({
                      value: r.mean_abs_shap,
                      itemStyle: {
                        color: r.provenance === "SIMULATED" ? "#7C3AED" : r.controllable ? "#0047AB" : "#6D8196",
                      },
                    })),
                  },
                ],
              }}
            />

            <EChart
              title="SHAP Summary Beeswarm Plot (Feature Magnitude vs Impact)"
              subtitle="Dot color maps normalized feature level: Blue = Low, Amber = Medium, Crimson = High"
              footerNote="Positive SHAP pushes model prediction higher than expected baseline E[f(x)]."
              provenance={sh.provenance}
              height={320}
              option={{
                tooltip: {
                  trigger: "item",
                  formatter: (p: any) => {
                    const v = p.data?.value || [];
                    return `${beeFeatures[Math.round(v[1])] || "Feature"}<br/>SHAP: <b>${fmtNum(v[0], 3)}</b><br/>Value: <b>${v[3]}</b>`;
                  },
                },
                xAxis: { type: "value", name: `SHAP Impact on ${sh.target} (${sh.target_unit})`, nameLocation: "middle", nameGap: 26 },
                yAxis: {
                  type: "value",
                  min: -0.5,
                  max: Math.max(0.5, beeFeatures.length - 0.5),
                  interval: 1,
                  axisLabel: {
                    fontSize: 10,
                    formatter: (val: number) => beeFeatures[Math.round(val)] || "",
                  },
                },
                series: [{ name: "SHAP Sample", type: "scatter", symbolSize: 6, data: beeData }],
              }}
            />
          </div>

          {/* Core SHAP Plots Row 2: Local Waterfall + Inverter Feature Impact Heatmap */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            <EChart
              title={`Local Waterfall Attribution (${loc.inverter_id || d.asset_id} @ ${loc.timestamp || "Sample"})`}
              subtitle={`Base E[f(x)] = ${fmtNum(sh.base_value, 2)} -> Prediction f(x) = ${fmtNum(loc.predicted_value, 2)} ${sh.target_unit}`}
              footerNote="Exact per-feature Shapley contributions pushing this single prediction above or below baseline."
              provenance={sh.provenance}
              height={320}
              option={{
                tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
                xAxis: { type: "value", name: `Δ Prediction (${sh.target_unit})`, nameLocation: "middle", nameGap: 26 },
                yAxis: {
                  type: "category",
                  data: [...waterfall].reverse().map((s) => `${s.display_name} = ${s.feature_value}`),
                  axisLabel: { fontSize: 10 },
                },
                series: [
                  {
                    name: "Local SHAP Contribution",
                    type: "bar",
                    data: [...waterfall].reverse().map((s) => ({
                      value: s.shap_value,
                      itemStyle: { color: s.shap_value >= 0 ? "#0F766E" : "#B91C1C" },
                    })),
                  },
                ],
              }}
            />

            {sh.feature_impact_heatmap && (
              <HeatmapChart
                title="Inverter × SHAP Feature Impact Heatmap (Mean |SHAP|)"
                rows={sh.feature_impact_heatmap.rows || []}
                cols={sh.feature_impact_heatmap.cols || []}
                cells={sh.feature_impact_heatmap.cells || []}
                minVal={0}
                provenance={sh.provenance}
              />
            )}
          </div>

          {/* All-Feature SHAP Dependence Explorer + Top 3 Overview */}
          {dependence.length > 0 && (
            <div className="space-y-4">
              {activeDep && (
                <div className="aegis-card space-y-3 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div>
                      <h3 className="font-display text-sm font-bold text-[#0047AB] dark:text-[#82C8E5]">
                        Interactive Parameter Dependence Explorer (All {dependence.length} Features)
                      </h3>
                      <p className="text-[11px] text-[#6D8196] dark:text-[#9EB0C2]">
                        Inspect how any input variable shifts the predicted output across its observed range [{activeDep.feature_min}, {activeDep.feature_max}] {activeDep.unit} · Linear SHAP slope = {activeDep.slope_shap_per_unit} {sh.target_unit}/{activeDep.unit || "unit"}
                      </p>
                    </div>
                    <select
                      value={activeDep.feature}
                      onChange={(e) => setSelectedDepFeature(e.target.value)}
                      aria-label="Dependence Feature Selector"
                      className="rounded border border-[#6D8196]/45 bg-transparent px-2.5 py-1 font-semibold text-slate-800 dark:bg-[#0B111A] dark:text-[#E8F1F8]"
                    >
                      {dependence.map((dep) => (
                        <option key={dep.feature} value={dep.feature}>
                          {dep.display_name} ({dep.unit || dep.feature})
                        </option>
                      ))}
                    </select>
                  </div>
                  <EChart
                    title={`Full-Detail SHAP Dependence · ${activeDep.display_name} vs Model Attribution (${sh.target_unit})`}
                    subtitle={`Slope=${activeDep.slope_shap_per_unit} ${sh.target_unit}/${activeDep.unit || "unit"} · Domain [${activeDep.feature_min}, ${activeDep.feature_max}]`}
                    provenance={sh.provenance}
                    height={270}
                    option={{
                      xAxis: { type: "value", name: `${activeDep.display_name} (${activeDep.unit || activeDep.feature})`, nameLocation: "middle", nameGap: 26 },
                      yAxis: { type: "value", name: `SHAP Impact (${sh.target_unit})` },
                      series: [
                        {
                          name: activeDep.display_name,
                          type: "scatter",
                          symbolSize: 7,
                          itemStyle: { color: "#0047AB", opacity: 0.78 },
                          data: activeDep.points || [],
                        },
                      ],
                    }}
                  />
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                {dependence.slice(0, 3).map((dep, idx) => (
                  <EChart
                    key={dep.feature}
                    title={`SHAP Dependence · ${dep.display_name}`}
                    subtitle={`Feature (X) vs SHAP (${sh.target_unit}) · Slope=${dep.slope_shap_per_unit}`}
                    provenance={sh.provenance}
                    height={250}
                    option={{
                      xAxis: { type: "value", name: dep.unit || dep.feature, nameLocation: "middle", nameGap: 24 },
                      yAxis: { type: "value", name: `SHAP (${sh.target_unit})` },
                      series: [
                        {
                          name: dep.display_name,
                          type: "scatter",
                          symbolSize: 6,
                          itemStyle: { color: AEGIS_CHART_PALETTE[idx % AEGIS_CHART_PALETTE.length], opacity: 0.72 },
                          data: dep.points || [],
                        },
                      ],
                    }}
                  />
                ))}
              </div>
            </div>
          )}

          {/* Complete Parameter Relationships, Equations & Co-Variation Matrix */}
          {paramRels.length > 0 && (
            <div className="space-y-3">
              <SectionHeader
                title={`All Parameter Physical & Statistical Relationships (${paramRels.length} Model Inputs)`}
                subtitle="Dynamically links Knowledge Graph causal equations, pairwise feature correlations, and SHAP attributions (never claims correlation = causation)"
              />
              <DataTable
                data={paramRels}
                pageSize={12}
                exportName={`aegis_parameter_relationships_${datasetId}`}
                columns={[
                  { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold">{String(c.getValue())}</span> },
                  { accessorKey: "mean_abs_shap", header: "Mean |SHAP|", cell: (c) => `${fmtNum(Number(c.getValue()), 4)} ${sh.target_unit}` },
                  { accessorKey: "response_direction", header: "SHAP Response" },
                  { accessorKey: "top_partner_summary", header: "Strongest Partner Corr" },
                  { accessorKey: "physical_edge_id", header: "KG Edge", cell: (c) => <Badge tone="info">{String(c.getValue())}</Badge> },
                  { accessorKey: "mathematical_equation", header: "Physical Equation / Context Role", cell: (c) => <span className="font-mono text-[10px]">{String(c.getValue())}</span> },
                  { accessorKey: "controllable", header: "Control", cell: (c) => <Badge tone={c.getValue() ? "ok" : "info"}>{c.getValue() ? "CTRL" : "CTX"}</Badge> },
                  { accessorKey: "provenance", header: "Provenance", cell: (c) => <ProvenanceBadge provenance={String(c.getValue())} /> },
                  { accessorKey: "explanation_narrative", header: "Engineering Relationship Narrative" },
                ]}
              />
            </div>
          )}

          {/* Constrained Counterfactual Scenarios & Ranked Investigation Priorities */}
          <SectionHeader
            title="Constrained Counterfactual Scenarios & Ranked Diagnostic Priorities"
            subtitle="Explicit separation of Model Explanations, Engineering Hypotheses, Counterfactual Sensitivity, and Human-Approved Checks"
          />

          <DataTable
            data={counterfactuals}
            pageSize={10}
            exportName={`aegis_counterfactuals_${datasetId}`}
            columns={[
              { accessorKey: "display_name", header: "Feature", cell: (c) => <span className="font-semibold">{String(c.getValue())}</span> },
              { accessorKey: "controllable", header: "Control Scope", cell: (c) => <Badge tone={c.getValue() ? "ok" : "info"}>{c.getValue() ? "CONTROLLABLE" : "CONTEXT ONLY"}</Badge> },
              { accessorKey: "current_value", header: "Observed", cell: (c) => `${c.getValue()} ${(c.row.original as any).unit}` },
              { accessorKey: "counterfactual_value", header: "Counterfactual", cell: (c) => `${c.getValue()} ${(c.row.original as any).unit}` },
              { accessorKey: "delta_prediction", header: "Δ Model Output", cell: (c) => fmtNum(Number(c.getValue()), 3) },
              { accessorKey: "within_engineering_bounds", header: "Bounds Valid", cell: (c) => <Badge tone={c.getValue() ? "ok" : "crit"}>{c.getValue() ? "VALID RANGE" : "OUT OF BOUNDS"}</Badge> },
              { accessorKey: "provenance", header: "Provenance", cell: (c) => <ProvenanceBadge provenance={String(c.getValue())} /> },
              { accessorKey: "interpretation", header: "Engineering Constraint & Boundary Note" },
            ]}
          />

          <DataTable
            data={priorities}
            pageSize={8}
            exportName={`aegis_shap_priorities_${datasetId}`}
            columns={[
              { accessorKey: "priority", header: "#" },
              { accessorKey: "classification", header: "Type", cell: (c) => <Badge tone="info">{String(c.getValue())}</Badge> },
              { accessorKey: "display_name", header: "Parameter", cell: (c) => <span className="font-semibold">{String(c.getValue())}</span> },
              { accessorKey: "observed_value", header: "Reading", cell: (c) => `${c.getValue()} ${(c.row.original as any).unit}` },
              { accessorKey: "shap_contribution", header: "SHAP Contrib", cell: (c) => fmtNum(Number(c.getValue()), 4) },
              { accessorKey: "provenance", header: "Provenance", cell: (c) => <ProvenanceBadge provenance={String(c.getValue())} /> },
              { accessorKey: "suggested_diagnostic_check", header: "Recommended Human Diagnostic Check (Zero Auto-Actuation)" },
            ]}
          />
        </>
      )}
    </div>
  );
}

