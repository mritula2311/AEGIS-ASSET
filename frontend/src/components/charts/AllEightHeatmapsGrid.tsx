"use client";

import React from "react";
import { HeatmapChart } from "@/components/charts/AnalyticsHelpers";
import { Badge, ProvenanceBadge } from "@/components/ui/primitives";

export function AllEightHeatmapsGrid({
  hm,
  resolution,
  corrMethod,
  baseProv = "MEASURED",
}: {
  hm: any;
  resolution: string;
  corrMethod: string;
  baseProv?: string;
}) {
  if (!hm) return null;

  return (
    <div className="space-y-4">
      <div className="aegis-card flex flex-wrap items-center justify-between gap-2 p-3 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="info">Timezone: {hm.timezone || "UTC"}</Badge>
          <Badge tone="ok">Aggregation: {resolution.toUpperCase()}</Badge>
          <span className="text-[#6D8196] dark:text-[#9EB0C2]">
            {hm.interpolation_policy || "Missing buckets remain explicitly absent; never zero-filled."}
          </span>
        </div>
        <ProvenanceBadge provenance={baseProv} />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        {/* 1. Inverter x Hour-of-Day Derating (%) */}
        {hm.inv_hour_derating?.supported ? (
          <HeatmapChart
            title="1. Inverter × Hour-of-Day Derating (%) Heatmap"
            rows={hm.inv_hour_derating.rows || []}
            cols={hm.inv_hour_derating.cols || []}
            cells={hm.inv_hour_derating.cells || []}
            minVal={0}
            provenance={hm.inv_hour_derating.provenance || "DERIVED"}
          />
        ) : (
          <div className="aegis-card flex flex-col justify-center p-4 text-xs">
            <div className="flex items-center justify-between">
              <strong className="text-slate-900 dark:text-[#E8F1F8]">1. Inverter × Hour-of-Day Derating (%)</strong>
              <ProvenanceBadge provenance="UNAVAILABLE" />
            </div>
            <p className="mt-2 text-[#6D8196]">Comparable daytime derating heatmap unavailable for the current filter.</p>
          </div>
        )}

        {/* 2. Inverter x Day-of-Week Efficiency (%) */}
        {hm.inv_weekday_efficiency?.supported ? (
          <HeatmapChart
            title="2. Inverter × Day-of-Week Conversion Efficiency (%) Heatmap"
            rows={hm.inv_weekday_efficiency.rows || []}
            cols={hm.inv_weekday_efficiency.cols || []}
            cells={hm.inv_weekday_efficiency.cells || []}
            minVal={85}
            maxVal={100}
            provenance={hm.inv_weekday_efficiency.provenance || "SIMULATED"}
          />
        ) : (
          <div className="aegis-card flex flex-col justify-center p-4 text-xs">
            <div className="flex items-center justify-between">
              <strong className="text-slate-900 dark:text-[#E8F1F8]">2. Inverter × Day-of-Week Conversion Efficiency (%)</strong>
              <ProvenanceBadge provenance="UNAVAILABLE" />
            </div>
            <p className="mt-2 text-[#6D8196] dark:text-[#9EB0C2]">
              {hm.inv_weekday_efficiency?.reason || "Direct efficiency requires measured DC and AC power (dc_power_kw absent). Switch to synthetic_pv_benchmark to inspect simulated efficiency heatmap."}
            </p>
          </div>
        )}

        {/* 3. Inverter x Hour-of-Day Temperature */}
        <HeatmapChart
          title={`3. Inverter × Hour-of-Day Temperature Heatmap (${hm.inv_hour_temp?.signal === "junction_temp_c" ? "IGBT Tj °C" : "Ambient Ta °C"})`}
          rows={hm.inv_hour_temp?.rows || []}
          cols={hm.inv_hour_temp?.cols || []}
          cells={hm.inv_hour_temp?.cells || []}
          provenance={hm.inv_hour_temp?.provenance || baseProv}
        />

        {/* 4. Inverter x Anomaly Occurrence */}
        <HeatmapChart
          title="4. Inverter × Anomaly Class Occurrence Count Heatmap"
          rows={hm.inv_anomaly_occurrence?.rows || []}
          cols={hm.inv_anomaly_occurrence?.cols || []}
          cells={hm.inv_anomaly_occurrence?.cells || []}
          minVal={0}
          provenance={hm.inv_anomaly_occurrence?.provenance || "DERIVED"}
        />

        {/* 5. Inverter x Persistent Anomaly */}
        <HeatmapChart
          title="5. Inverter × Persistent & Sustained Anomaly Heatmap"
          rows={hm.inv_persistent_anomaly?.rows || []}
          cols={hm.inv_persistent_anomaly?.cols || []}
          cells={hm.inv_persistent_anomaly?.cells || []}
          minVal={0}
          provenance={hm.inv_persistent_anomaly?.provenance || "DERIVED"}
        />

        {/* 6. Signal Correlation Heatmap */}
        <HeatmapChart
          title={`6. Signal Correlation Matrix (${String(hm.correlation?.method || corrMethod).toUpperCase()})`}
          rows={hm.correlation?.variables || []}
          cols={hm.correlation?.variables || []}
          cells={hm.correlation?.cells || []}
          minVal={-1}
          maxVal={1}
          diverging
          provenance="DERIVED"
        />

        {/* 7. SHAP Feature-Impact Heatmap */}
        {hm.feature_impact?.supported ? (
          <HeatmapChart
            title={`7. SHAP Feature-Impact Heatmap (Mean |SHAP| · ${hm.feature_impact.explainer_family || "TreeExplainer"})`}
            rows={hm.feature_impact.rows || []}
            cols={hm.feature_impact.cols || []}
            cells={hm.feature_impact.cells || []}
            minVal={0}
            provenance={hm.feature_impact.provenance || "PREDICTED"}
          />
        ) : (
          <div className="aegis-card flex flex-col justify-center p-4 text-xs">
            <div className="flex items-center justify-between">
              <strong className="text-slate-900 dark:text-[#E8F1F8]">7. SHAP Feature-Impact Heatmap</strong>
              <ProvenanceBadge provenance="UNAVAILABLE" />
            </div>
            <p className="mt-2 text-[#6D8196]">{hm.feature_impact?.reason || "SHAP feature-impact matrix unavailable for this model slice."}</p>
          </div>
        )}

        {/* 8. Missing-Data & Signal-Quality Deficit Heatmap */}
        <HeatmapChart
          title="8. Missing-Data & Signal-Quality Deficit Heatmap (% Absent)"
          rows={hm.missing_data_dq?.rows || []}
          cols={hm.missing_data_dq?.cols || []}
          cells={hm.missing_data_dq?.cells || []}
          minVal={0}
          maxVal={100}
          provenance={hm.missing_data_dq?.provenance || baseProv}
        />

        {/* Preserved Extended Heatmaps (Inverter x Time, Date x Hour, Severity Matrix) */}
        <HeatmapChart
          title={`Preserved: Inverter × Time Heatmap (${hm.metric} [${hm.metric_unit || ""}], ${resolution})`}
          rows={hm.inverter_time?.rows || []}
          cols={hm.inverter_time?.cols || []}
          cells={hm.inverter_time?.cells || []}
          provenance={baseProv}
        />
        <HeatmapChart
          title={`Preserved: Date × Hour-of-Day Operating Heatmap (${hm.metric} [${hm.metric_unit || ""}])`}
          rows={hm.date_hour?.rows || []}
          cols={hm.date_hour?.cols || []}
          cells={hm.date_hour?.cells || []}
          provenance={baseProv}
        />
        <HeatmapChart
          title="Preserved: Inverter × Provisional Severity Indicator Matrix (0–100)"
          rows={hm.severity_matrix?.rows || []}
          cols={hm.severity_matrix?.cols || []}
          cells={hm.severity_matrix?.cells || []}
          minVal={0}
          maxVal={100}
          provenance="DERIVED"
        />
      </div>
    </div>
  );
}

