"""Dedicated PV Inverter Engineering, Derating, Efficiency, Thermal, Parameter & Alert Service Layer."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from backend.app.core.cache import BACKEND_CACHE
from backend.app.services import platform_service as psvc
from engineering.alerts import generate_engineering_alerts
from engineering.derating import (
    STATUS_NOT_AVAILABLE,
    analyze_inverter_derating,
    compute_efficiency_analysis,
    compute_parameter_health_table,
    compute_thermal_impact_analysis,
    predict_derating_horizon,
    simulate_missing_inverter_telemetry,
)
from engineering.registry import DATA_REQUIREMENTS_FULL_THERMAL_VALIDATION, get_threshold_policy
from storage.db import (
    ApprovalRecord,
    Asset,
    AssetConfiguration,
    DataQualityEvent,
    EvidenceRecord,
    HealthAssessment,
    Investigation,
    Signal,
    get_db,
)


def _asset_config_for(asset_id: str | None, df: pd.DataFrame) -> dict[str, Any]:
    db = get_db()
    if asset_id and asset_id != "All Assets":
        rows = db.fetch_table(AssetConfiguration, limit=1, filters={"asset_id": asset_id})
        if rows:
            return dict(rows[0])
    # Fleet / All Assets fallback only from persisted AssetConfiguration or dataset column
    if "inverter_id" in df and df["inverter_id"].notna().any():
        first_inv = str(df["inverter_id"].iloc[0])
        rows = db.fetch_table(AssetConfiguration, limit=1, filters={"asset_id": first_inv})
        if rows:
            return dict(rows[0])
    return {}


def _resolve_scope(
    dataset_id: str,
    asset_id: str | None,
    date_start: str | None,
    date_end: str | None,
) -> tuple[pd.DataFrame, dict[str, Any], str, dict[str, Any], dict[str, str]]:
    df, manifest = psvc.compute_enriched_dataset(dataset_id)
    invs = sorted(df["inverter_id"].dropna().unique().tolist()) if "inverter_id" in df else []
    selected_inv = asset_id if (asset_id and asset_id != "All Assets" and asset_id in invs) else (invs[0] if invs else "All Assets")
    sub = psvc._filter_df(df, asset_id=None if (asset_id == "All Assets" or not asset_id) else asset_id, date_start=date_start, date_end=date_end).copy()
    # For single-inverter charts/KPIs when All Assets is selected, pick selected_inv for clean per-inverter KPI comparison
    inv_sub = psvc._filter_df(df, asset_id=selected_inv, date_start=date_start, date_end=date_end).copy()
    db = get_db()
    prov_map = {s["signal_name"]: s["provenance"] for s in db.fetch_table(Signal, limit=250, filters={"dataset_id": dataset_id})}
    cfg = _asset_config_for(selected_inv, inv_sub)
    return (inv_sub if asset_id in (None, "", "All Assets") else sub), manifest, selected_inv, cfg, prov_map


def _compute_core_bundle(
    dataset_id: str,
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    cache_key = f"eng_bundle::{dataset_id}::{asset_id or 'DEFAULT'}::{date_start or ''}::{date_end or ''}"

    def _build() -> dict[str, Any]:
        sub, manifest, selected_inv, cfg, prov_map = _resolve_scope(dataset_id, asset_id, date_start, date_end)
        policy = get_threshold_policy()
        der = analyze_inverter_derating(sub, asset_config=cfg, provenance_map=prov_map, dataset_id=dataset_id, policy=policy)
        frame = der.get("frame") if der.get("frame") is not None else sub
        eff = compute_efficiency_analysis(sub, derating_frame=frame, provenance_map=prov_map, dataset_id=dataset_id, policy=policy)
        therm = compute_thermal_impact_analysis(frame, asset_config=cfg, derating_res=der, dataset_id=dataset_id, policy=policy)
        is_synthetic = (dataset_id == "synthetic_pv_benchmark") or (manifest.get("source_type") == "SYNTHETIC_PROXY")
        sim_bundle = simulate_missing_inverter_telemetry(frame, asset_config=cfg, dataset_id=dataset_id) if is_synthetic else {"supported": False, "signals": {}, "efficiency_preview": None, "thermal_preview": None}
        pred = predict_derating_horizon(frame, dataset_id=dataset_id, asset_id=selected_inv)
        app = psvc.check_model_applicability(sub, asset_config=cfg, provenance_map=prov_map)
        phealth = compute_parameter_health_table(frame, asset_config=cfg, provenance_map=prov_map, dataset_id=dataset_id, applicability=app)
        if is_synthetic:
            sim_sigs = sim_bundle.get("signals", {})
            for prow in phealth.get("parameters", []):
                if prow["validity_status"] == "UNAVAILABLE" and prow["parameter"] in sim_sigs:
                    prow["simulated_value"] = sim_sigs[prow["parameter"]]

        db = get_db()
        invs = db.fetch_table(Investigation, limit=200, filters={"dataset_id": dataset_id})
        if selected_inv != "All Assets":
            invs = [i for i in invs if i.get("asset_id") == selected_inv]
        dq_events = db.fetch_table(DataQualityEvent, limit=200, filters={"dataset_id": dataset_id})
        if selected_inv != "All Assets":
            dq_events = [e for e in dq_events if e.get("asset_id") in (selected_inv, None)]

        alerts = generate_engineering_alerts(
            dataset_id=dataset_id,
            asset_id=selected_inv,
            derating_res=der,
            efficiency_res=eff,
            thermal_res=therm,
            forecast_res=pred,
            param_health=phealth,
            investigations=invs,
            dq_events=dq_events,
            policy=policy,
        )
        return {
            "manifest": manifest,
            "selected_inverter": selected_inv,
            "config": cfg,
            "prov_map": prov_map,
            "policy": policy,
            "derating": der,
            "efficiency": eff,
            "thermal": therm,
            "prediction": pred,
            "parameter_health": phealth,
            "simulated_bundle": sim_bundle,
            "applicability": app,
            "investigations": invs,
            "dq_events": dq_events,
            "alerts": alerts,
        }

    return BACKEND_CACHE.get_or_set(cache_key, _build)


def get_inverter_executive_overview(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    """Assemble the complete Section 3 PV Inverter Engineering Executive Overview."""
    b = _compute_core_bundle(dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    der = b["derating"]
    eff = b["efficiency"]
    therm = b["thermal"]
    pred = b["prediction"]
    phealth = b["parameter_health"]["summary"]
    alerts = b["alerts"]
    selected_inv = b["selected_inverter"]
    frame: pd.DataFrame = der.get("frame") if der.get("frame") is not None else pd.DataFrame()
    manifest = b["manifest"]
    prov = manifest.get("source_type", "UNKNOWN")

    # Data availability across primary channels
    avail_pct = None
    if not frame.empty:
        req_cols = [c for c in ["ac_power_kw", "irradiance_wm2", "ambient_temp_c"] if c in frame]
        if req_cols:
            avail_pct = round(float(frame[req_cols].notna().mean().mean() * 100.0), 2)

    # Latest thermal condition stats for KPI D
    tj_row = next((r for r in therm.get("thermal_parameters", []) if r["parameter"] == "junction_temp_c"), None)
    tj_latest = tj_row.get("latest_value") if tj_row else None
    tj_lim = therm.get("tj_limit_c")
    tj_headroom = round(float(tj_lim) - float(tj_latest), 2) if (tj_lim is not None and tj_latest is not None) else None
    tj_trend = "UNAVAILABLE"
    if therm.get("junction_temp_supported") and "junction_temp_c" in frame:
        t_tail = frame["junction_temp_c"].dropna().tail(24).values
        if len(t_tail) >= 6:
            slope = float(np.polyfit(np.arange(len(t_tail)), t_tail, 1)[0])
            tj_trend = "RISING" if slope > 0.15 else ("COOLING" if slope < -0.15 else "STABLE")

    # Alert category breakdown for KPI F
    active_alerts = [a for a in alerts if a["lifecycle"] == "ACTIVE"]
    alert_counts = {
        "total_active": len(active_alerts),
        "derating_alerts": sum(1 for a in active_alerts if a["category"] in ("DERATING_DETECTED", "DERATING_SEVERITY_INCREASING", "PREDICTED_DERATING", "ABNORMAL_AC_DEVIATION")),
        "thermal_alerts": sum(1 for a in active_alerts if a["category"] in ("IGBT_TEMPERATURE_ANOMALY", "HIGH_THERMAL_LOADING")),
        "efficiency_alerts": sum(1 for a in active_alerts if a["category"] == "EFFICIENCY_DETERIORATION"),
        "parameter_alerts": sum(1 for a in active_alerts if a["category"] == "ABNORMAL_PARAMETER_TREND"),
        "data_quality_alerts": sum(1 for a in active_alerts if a["category"] in ("SENSOR_RELIABILITY_DEGRADATION", "INSUFFICIENT_EVIDENCE", "HIGH_MODEL_UNCERTAINTY")),
    }

    # AI investigation status counts for KPI H
    db = get_db()
    all_invs = db.fetch_table(Investigation, limit=200, filters={"dataset_id": dataset_id})
    if asset_id and asset_id != "All Assets":
        all_invs = [i for i in all_invs if i.get("asset_id") == asset_id]
    all_approvals = db.fetch_table(ApprovalRecord, limit=200)
    approved_inv_ids = {a["investigation_id"] for a in all_approvals}
    inv_status_kpi = {
        "total_investigations": len(all_invs),
        "requiring_attention": sum(1 for i in all_invs if i.get("evidence_status") in ("FURTHER_INVESTIGATION_REQUIRED", "INSUFFICIENT_EVIDENCE", "MODEL_NOT_APPLICABLE")),
        "confirmed_findings": sum(1 for i in all_invs if i.get("evidence_status") in ("SUPPORTED", "SUPPORTED_WITH_LIMITATIONS")),
        "further_investigation_required": sum(1 for i in all_invs if i.get("evidence_status") == "FURTHER_INVESTIGATION_REQUIRED"),
        "pending_human_approvals": sum(1 for i in all_invs if i["id"] not in approved_inv_ids),
    }

    # Build 9 engineering chart series (strided <= 450 points)
    step = max(1, len(frame) // 450) if not frame.empty else 1
    ts_slice = frame.iloc[::step] if not frame.empty else pd.DataFrame()
    engineering_ts = []
    irr_power_rel = []
    if not ts_slice.empty:
        for _, r in ts_slice.iterrows():
            ts_str = str(r.get("timestamp", ""))
            engineering_ts.append({
                "timestamp": ts_str,
                "actual_ac_kw": psvc._clean_json_val(r.get("ac_power_kw")),
                "expected_ac_kw": psvc._clean_json_val(r.get("expected_ac_kw")),
                "derating_pct": psvc._clean_json_val(r.get("derating_pct")),
                "power_loss_kw": psvc._clean_json_val(max(0.0, float(r["power_loss_kw"])) if pd.notna(r.get("power_loss_kw")) else None),
                "junction_temp_c": psvc._clean_json_val(r.get("junction_temp_c")),
                "heatsink_temp_c": psvc._clean_json_val(r.get("heatsink_temp_c")),
                "ambient_temp_c": psvc._clean_json_val(r.get("ambient_temp_c")),
                "irradiance_wm2": psvc._clean_json_val(r.get("irradiance_wm2")),
            })
            if pd.notna(r.get("irradiance_wm2")) and pd.notna(r.get("ac_power_kw")):
                irr_power_rel.append({
                    "irradiance_wm2": psvc._clean_json_val(r["irradiance_wm2"]),
                    "ac_power_kw": psvc._clean_json_val(r["ac_power_kw"]),
                    "ambient_temp_c": psvc._clean_json_val(r.get("ambient_temp_c")),
                    "expected_ac_kw": psvc._clean_json_val(r.get("expected_ac_kw")),
                })

    # Top contributing parameters (Chart 8): combine parameter health changes & forecast feature correlations
    drv_map = {d["parameter"]: d for d in pred.get("top_influencing_features", [])}
    contributing_params = []
    for prow in b["parameter_health"]["parameters"]:
        if prow["validity_status"] == "UNAVAILABLE":
            continue
        p = prow["parameter"]
        drv = drv_map.get(p, {})
        contributing_params.append({
            "parameter": p,
            "display_name": prow["display_name"],
            "latest_value": prow["latest_value"],
            "unit": prow["unit"],
            "trend": prow["trend"],
            "derating_correlation": drv.get("correlation", 0.0),
            "abs_importance": drv.get("abs_correlation", 0.0),
            "classification": prow["measurement_classification"],
        })
    contributing_params.sort(key=lambda x: (-x["abs_importance"], 0 if "ABNORMAL" in x["trend"] else 1))

    # Plain-language Current Operating Assessment (Section 3 narrative)
    events = der.get("events", [])
    top_ev = events[0] if events else None
    comp_pct = der.get("latest_derating_pct")
    eff_msg = (
        f"Measured/synthetic conversion efficiency is {eff['current_efficiency_pct']}% (deviation {eff['efficiency_deviation_pct']:+.2f}% vs baseline, trend {eff['trend_direction']})."
        if eff.get("supported")
        else eff["reason"]
    )
    therm_msg = (
        f"Latest IGBT junction temperature is {tj_latest} °C ({'SYNTHETIC_PROXY demo only' if therm['is_synthetic_proxy'] else 'measured'}; "
        f"headroom {tj_headroom if tj_headroom is not None else 'unconfigured'} °C)."
        if therm.get("junction_temp_supported")
        else "Internal IGBT junction temperature and heatsink sensors are ABSENT in this dataset; thermal contribution cannot be verified or inferred."
    )
    top_mech = top_ev["mechanism"] if top_ev else ("Normal operation" if der.get("operating_status") == "Normal" else "FURTHER_INVESTIGATION_REQUIRED")
    assessment = {
        "what_is_happening": (
            f"Inverter {selected_inv} is classified as `{der.get('operating_status', 'Insufficient Evidence')}` using reference model `{der.get('expected_power_model') or 'Unavailable'}`. "
            + (
                f"Latest comparable daytime interval shows {comp_pct}% derating (Actual={der.get('latest_comparable_actual_kw')} kW vs Expected={der.get('latest_comparable_expected_kw')} kW, active duration={der.get('active_condition_duration_min')} min). "
                if comp_pct is not None
                else "Latest interval is non-comparable (nighttime/low irradiance). "
            )
            + f"{len(events)} sustained derating episodes were detected across {der.get('comparable_intervals', 0):,} comparable daytime intervals."
        ),
        "which_parameters_are_changing": (
            ", ".join(f"{c['display_name']} (corr={c['derating_correlation']:+.2f}, trend={c['trend']})" for c in contributing_params[:4])
            or "No abnormal continuous parameter shifts detected in comparable signals."
        ),
        "likely_mechanism": (
            f"Primary discriminated mechanism: `{top_mech}`. "
            + (top_ev["note"] if top_ev else "Output remains within expected daytime performance band relative to irradiance and ambient temperature.")
        ),
        "estimated_impact": (
            f"Cumulative lost AC energy across detected episodes: {der.get('total_event_energy_loss_kwh', 0.0)} kWh. {eff_msg}"
        ),
        "supporting_evidence": (
            f"Data provenance: {prov}; {phealth['monitored_parameters']} of {phealth['total_catalog_parameters']} catalog parameters monitored; "
            + (f"Forecast chronological MAE={pred.get('chronological_mae_pct')}%. " if pred.get("supported") else "")
            + therm_msg
        ),
        "what_is_not_yet_known": (
            "; ".join(r["item"] for r in DATA_REQUIREMENTS_FULL_THERMAL_VALIDATION[:4])
            if not therm.get("junction_temp_supported")
            else "Real-world OEM Bayerer fatigue curves (Miner RUL remains blocked) and field verification beyond synthetic proxy scenarios."
        ),
        "recommended_investigation": (
            active_alerts[0]["recommended_action"]
            if active_alerts
            else "Continue scheduled monitoring; review AEGMO VOI recommendations for instrumentation upgrades."
        ),
    }

    return {
        "selected_inverter": selected_inv,
        "dataset_id": dataset_id,
        "provenance": prov,
        "kpis": {
            "inverter_operating_condition": {
                "selected_inverter": selected_inv,
                "operating_status": der.get("operating_status", "Insufficient Evidence"),
                "last_observation": der.get("latest_timestamp"),
                "data_availability_pct": avail_pct,
                "comparable_intervals": der.get("comparable_intervals", 0),
            },
            "current_derating": {
                "comparable": bool(der.get("supported") and der.get("latest_derating_pct") is not None),
                "derating_pct": der.get("latest_derating_pct"),
                "actual_ac_kw": der.get("latest_comparable_actual_kw") if der.get("latest_comparable_actual_kw") is not None else der.get("latest_actual_kw"),
                "expected_ac_kw": der.get("latest_comparable_expected_kw"),
                "estimated_power_loss_kw": der.get("latest_power_loss_kw"),
                "duration_minutes": der.get("active_condition_duration_min", 0.0),
                "expected_power_model": der.get("expected_power_model"),
                "event_count": der.get("event_count", 0),
                "total_event_energy_loss_kwh": der.get("total_event_energy_loss_kwh", 0.0),
            },
            "conversion_efficiency": {
                "supported": eff.get("supported", False),
                "status": eff.get("status", STATUS_NOT_AVAILABLE),
                "current_efficiency_pct": eff.get("current_efficiency_pct"),
                "expected_efficiency_pct": eff.get("reference_efficiency_pct"),
                "efficiency_deviation_pct": eff.get("efficiency_deviation_pct"),
                "trend": eff.get("trend_direction", "UNAVAILABLE"),
                "reason": eff.get("reason") or eff.get("reference_note"),
                "simulated_preview": eff.get("simulated_preview"),
            },
            "igbt_thermal_condition": {
                "supported": therm.get("junction_temp_supported", False),
                "junction_temp_c": tj_latest,
                "classification": (tj_row or {}).get("status", STATUS_NOT_AVAILABLE),
                "thermal_headroom_c": tj_headroom,
                "tj_limit_c": tj_lim,
                "limit_source": therm.get("tj_limit_source"),
                "trend": tj_trend,
                "thermal_risk": (
                    "HIGH" if (tj_headroom is not None and tj_headroom < 10.0) else
                    ("MODERATE" if (tj_headroom is not None and tj_headroom < 22.0) else
                     ("LOW" if therm.get("junction_temp_supported") else "UNAVAILABLE"))
                ),
                "validation_status": "SYNTHETIC_BENCHMARK_ONLY (Not Field Validated)" if therm.get("is_synthetic_proxy") else ("BLOCKED — MISSING TELEMETRY" if not therm.get("junction_temp_supported") else "MEASURED"),
                "simulated_preview": therm.get("simulated_preview"),
            },
            "predicted_derating": {
                "supported": pred.get("supported", False),
                "predicted_derating_pct": pred.get("predicted_derating_pct"),
                "prediction_horizon": pred.get("prediction_horizon"),
                "expected_power_loss_kw": pred.get("predicted_power_loss_kw"),
                "uncertainty_90_pct": pred.get("prediction_interval_90_pct"),
                "supporting_model": pred.get("model_id"),
                "applicable_conditions": pred.get("applicable_conditions"),
                "mae_pct": pred.get("chronological_mae_pct"),
                "reason": pred.get("reason"),
            },
            "engineering_alerts": alert_counts,
            "parameter_health": phealth,
            "ai_investigation_status": inv_status_kpi,
        },
        "charts": {
            "engineering_ts": engineering_ts,
            "tj_limit_c": tj_lim,
            "tj_limit_source": therm.get("tj_limit_source"),
            "efficiency_supported": eff.get("supported", False),
            "efficiency_ts": eff.get("timeseries", []),
            "simulated_efficiency_ts": (eff.get("simulated_preview") or {}).get("timeseries", []),
            "simulated_thermal_ts": (therm.get("simulated_preview") or {}).get("series", []),
            "simulated_tj_limit_c": (therm.get("simulated_preview") or {}).get("tj_limit_c"),
            "irradiance_temp_power": irr_power_rel,
            "derating_events_timeline": events[:40],
            "contributing_parameters": contributing_params[:10],
            "predicted_vs_observed_derating": pred.get("predicted_vs_observed_trace", []),
        },
        "operating_assessment": assessment,
        "alerts_preview": alerts[:10],
    }


def get_derating_workspace(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    b = _compute_core_bundle(dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    der = dict(b["derating"])
    frame = der.pop("frame", pd.DataFrame())
    step = max(1, len(frame) // 600) if not frame.empty else 1
    ts_cols = [c for c in ["timestamp", "inverter_id", "ac_power_kw", "expected_ac_kw", "derating_pct", "power_loss_kw", "irradiance_wm2", "ambient_temp_c", "junction_temp_c", "heatsink_temp_c", "efficiency_pct"] if c in frame]
    return {
        "dataset_id": dataset_id,
        "selected_inverter": b["selected_inverter"],
        "provenance": b["manifest"].get("source_type"),
        "derating_summary": der,
        "prediction": b["prediction"],
        "threshold_policy": b["policy"],
        "timeseries": psvc._clean_records(frame.iloc[::step][ts_cols]) if ts_cols else [],
    }


def get_efficiency_workspace(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    b = _compute_core_bundle(dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    return {
        "dataset_id": dataset_id,
        "selected_inverter": b["selected_inverter"],
        "provenance": b["manifest"].get("source_type"),
        "efficiency": b["efficiency"],
        "data_requirements": DATA_REQUIREMENTS_FULL_THERMAL_VALIDATION,
    }


def get_parameter_monitoring_workspace(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    b = _compute_core_bundle(dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    frame: pd.DataFrame = b["derating"].get("frame") if b["derating"].get("frame") is not None else pd.DataFrame()
    step = max(1, len(frame) // 650) if not frame.empty else 1
    cand_cols = [
        "timestamp", "inverter_id", "ac_power_kw", "expected_ac_kw", "dc_power_kw", "dc_voltage_v", "dc_current_a",
        "ac_voltage_v", "ac_current_a", "irradiance_wm2", "ambient_temp_c", "heatsink_temp_c", "junction_temp_c",
        "efficiency_pct", "estimated_losses_kw", "power_factor", "wind_speed_ms", "derating_pct", "cpdu_quality_q", "anomaly_flag",
    ]
    ts_cols = [c for c in cand_cols if c in frame and frame[c].notna().any()]
    avail_signals = [c for c in ts_cols if c not in ("timestamp", "inverter_id", "cpdu_quality_q", "anomaly_flag")]
    rows_ts = psvc._clean_records(frame.iloc[::step][ts_cols]) if ts_cols else []
    is_synth = (dataset_id == "synthetic_pv_benchmark") or (b["manifest"].get("source_type") == "SYNTHETIC_PROXY")
    # Never inject simulated fallback columns onto MEASURED datasets (Section 4 & 8 strict isolation)
    sim_eff_rows = ((b.get("simulated_bundle") or {}).get("efficiency_preview") or {}).get("timeseries", []) if is_synth else []
    sim_th_rows = ((b.get("simulated_bundle") or {}).get("thermal_preview") or {}).get("series", []) if is_synth else []
    sim_by_ts = {str(r.get("timestamp", ""))[:19]: r for r in sim_th_rows}
    sim_eff_by_ts = {str(r.get("timestamp", ""))[:19]: r for r in sim_eff_rows}
    extra_sim_cols: list[str] = []
    if is_synth and "junction_temp_c" not in avail_signals and sim_th_rows:
        extra_sim_cols = ["junction_temp_c (SIM)", "heatsink_temp_c (SIM)", "efficiency_pct (SIM)", "dc_power_kw (SIM)", "estimated_losses_kw (SIM)"]
        for r in rows_ts:
            tk = str(r.get("timestamp", ""))[:19]
            st = sim_by_ts.get(tk, {})
            se = sim_eff_by_ts.get(tk, {})
            r["junction_temp_c (SIM)"] = st.get("junction_temp_c")
            r["heatsink_temp_c (SIM)"] = st.get("heatsink_temp_c")
            r["efficiency_pct (SIM)"] = se.get("efficiency_pct")
            r["dc_power_kw (SIM)"] = se.get("dc_power_kw")
            r["estimated_losses_kw (SIM)"] = st.get("estimated_losses_kw")

    return {
        "dataset_id": dataset_id,
        "selected_inverter": b["selected_inverter"],
        "provenance": b["manifest"].get("source_type"),
        "parameter_table": b["parameter_health"]["parameters"],
        "parameter_summary": b["parameter_health"]["summary"],
        "available_signals": avail_signals + extra_sim_cols,
        "events": b["derating"].get("events", [])[:25],
        "timeseries": rows_ts,
    }


def get_thermal_workspace_enriched(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    base = psvc.get_thermal_intelligence(dataset_id=dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    b = _compute_core_bundle(dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    base["selected_inverter"] = b["selected_inverter"]
    base["thermal_impact"] = b["thermal"]
    base["derating_events"] = b["derating"].get("events", [])[:20]
    return base


def get_alerts_workspace(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    b = _compute_core_bundle(dataset_id, asset_id=asset_id, date_start=date_start, date_end=date_end)
    return {
        "dataset_id": dataset_id,
        "selected_inverter": b["selected_inverter"],
        "provenance": b["manifest"].get("source_type"),
        "alerts": b["alerts"],
        "threshold_policy": b["policy"],
    }

