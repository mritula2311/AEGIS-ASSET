"""Core application service layer connecting FastAPI endpoints to AEGIS Python domain modules without Streamlit."""
from __future__ import annotations

import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import joblib
import numpy as np
import pandas as pd

APP_ROOT = Path(__file__).resolve().parents[3]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from agents.orchestrator import InvestigationOrchestrator
from asset_modules.registry import get_asset_module, list_asset_module_summaries
from backend.app.core.cache import BACKEND_CACHE
from config import (
    ARTIFACTS_DIR,
    ASSET_CLASS_REGISTRY,
    DEFAULT_SAFETY_LIMITS,
    MANIFESTS_DATA_DIR,
    PROCESSED_DATA_DIR,
    PROVENANCE_MEASURED_PUBLIC,
    PROVENANCE_SYNTHETIC_PROXY,
    REPORTS_DIR,
    SYNTHETIC_DATA_DIR,
    ZENODO_CATALOG,
)
from data.pipeline import run_canonical_pipeline
from engineering.models import (
    ENGINEERING_LIB_VERSION,
    MODEL_CAPABILITY_REGISTRY,
    check_model_applicability,
    compute_efficiency_and_losses,
    compute_igbt_fatigue,
    detect_drift_cusum_ewma,
    expected_pv_power_baseline,
    extract_thermal_cycles_rainflow,
    rank_value_of_information,
    thermal_rc_steady_state,
    uncertainty_and_sensitivity_analysis,
)
from models.analytics import run_cpdu_engine, simulate_bess_cpdu, simulate_transformer_cpdu
from reports.generator import (
    REPORT_TYPES,
    build_investigation_report_payload,
    export_report_csv_bytes,
    export_report_excel_bytes,
    export_report_pdf_bytes,
)
from storage.db import (
    AegisDB,
    AgentEvent,
    ApprovalRecord,
    Asset,
    AssetConfiguration,
    AuditLog,
    DataQualityEvent,
    Dataset,
    EvidenceRecord,
    HealthAssessment,
    Investigation,
    ModelExecution,
    ModelRecord,
    ModelVersion,
    ReportRecord,
    Signal,
    ToolExecution,
    _file_sha256,
    get_db,
)


def _clean_json_val(v: Any) -> Any:
    if isinstance(v, (np.floating, float)):
        return None if (np.isnan(v) or np.isinf(v)) else round(float(v), 5)
    if isinstance(v, (np.integer, int)):
        return int(v)
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if pd.isna(v) if not isinstance(v, (list, dict)) else False:
        return None
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    if isinstance(v, datetime):
        return v.isoformat()
    return v


def _clean_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [{k: _clean_json_val(v) for k, v in row.items()} for row in df.to_dict(orient="records")]


def load_dataset_dataframe(dataset_id: str = "zenodo_17775544") -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load canonical CSV and manifest for a dataset_id cleanly via backend TTL cache."""

    def _loader() -> tuple[pd.DataFrame, dict[str, Any]]:
        db = get_db()
        ds_rows = db.fetch_table(Dataset, limit=1, filters={"id": dataset_id})
        if ds_rows and Path(ds_rows[0]["processed_path"]).exists():
            p = Path(ds_rows[0]["processed_path"])
            mp = Path(ds_rows[0]["manifest_path"]) if ds_rows[0].get("manifest_path") else None
            df = pd.read_csv(p, parse_dates=["timestamp"])
            manifest = json.loads(mp.read_text(encoding="utf-8")) if mp and mp.exists() else {
                "dataset_id": dataset_id,
                "name": ds_rows[0]["name"],
                "source_type": ds_rows[0]["source_type"],
            }
            return df, manifest

        if dataset_id == "zenodo_17775544":
            p = PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv"
            mp = PROCESSED_DATA_DIR / "zenodo_17775544" / "dataset_manifest.json"
            if p.exists():
                return pd.read_csv(p, parse_dates=["timestamp"]), json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {"dataset_id": dataset_id, "source_type": PROVENANCE_MEASURED_PUBLIC}
            res = run_canonical_pipeline(source_type="zenodo", record_id="17775544", db=db)
            return res["df"], res["manifest"]

        if dataset_id == "synthetic_pv_benchmark":
            p = SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "canonical_telemetry.csv"
            mp = SYNTHETIC_DATA_DIR / "synthetic_pv_benchmark" / "dataset_manifest.json"
            if p.exists():
                return pd.read_csv(p, parse_dates=["timestamp"]), json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {"dataset_id": dataset_id, "source_type": PROVENANCE_SYNTHETIC_PROXY}
            res = run_canonical_pipeline(source_type="synthetic", db=db)
            return res["df"], res["manifest"]

        raise FileNotFoundError(f"Dataset `{dataset_id}` is not registered or processed CSV is missing.")

    return BACKEND_CACHE.get_or_set(f"ds::{dataset_id}", _loader)


def compute_enriched_dataset(
    dataset_id: str,
    cpdu_window: int = 12,
    cpdu_z: float = 2.5,
    cpdu_pmin: float = 0.5,
    cpdu_qmin: float = 0.7,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Run offline SHA-256 verified inference & CPDU gating strictly via backend cache."""
    cache_key = f"enriched::{dataset_id}::{cpdu_window}::{cpdu_z}::{cpdu_pmin}::{cpdu_qmin}"

    def _compute() -> tuple[pd.DataFrame, dict[str, Any]]:
        raw_df, manifest = load_dataset_dataframe(dataset_id)
        d = raw_df.copy()
        db = get_db()
        reg_models = {r["id"]: r for r in db.fetch_table(ModelRecord, limit=120, filters={"dataset_id": dataset_id})}

        art_dir = ARTIFACTS_DIR / dataset_id
        if not art_dir.exists():
            if {"irradiance_wm2", "ambient_temp_c", "rack_area_m2"}.issubset(d.columns):
                d["physics_baseline"] = expected_pv_power_baseline(d["irradiance_wm2"], d["ambient_temp_c"], d["rack_area_m2"])
            return d, manifest

        target_is_power = dataset_id == "zenodo_17775544" or ("ac_power_kw" in d and "junction_temp_c" not in d)
        if target_is_power and {"irradiance_wm2", "ambient_temp_c", "rack_area_m2"}.issubset(d.columns):
            d["physics_baseline"] = expected_pv_power_baseline(d["irradiance_wm2"], d["ambient_temp_c"], d["rack_area_m2"])
            pred_prefix = "pred_power"
            target_col = "ac_power_kw"
        elif {"estimated_losses_kw", "heatsink_temp_c"}.issubset(d.columns):
            d["physics_baseline"] = thermal_rc_steady_state(
                d["estimated_losses_kw"],
                heatsink_temp_c=d["heatsink_temp_c"],
                ambient_temp_c=d.get("ambient_temp_c"),
                irradiance_wm2=d.get("irradiance_wm2"),
                allow_uncalibrated_demo=True,
            )["tj_c"]
            d["tj_physics_c"] = d["physics_baseline"]
            pred_prefix = "pred_tj"
            target_col = "junction_temp_c"
        else:
            return d, manifest

        def _safe_load(slug: str) -> dict[str, Any] | None:
            m_id = f"{dataset_id}__{slug}"
            rm = reg_models.get(m_id)
            if rm and rm.get("approval_status") == "DEPRECATED":
                return None
            fpath = art_dir / f"{m_id}.joblib"
            if not fpath.exists():
                return None
            if rm and rm.get("artifact_checksum") and _file_sha256(str(fpath)) != rm["artifact_checksum"]:
                return None
            try:
                return joblib.load(fpath)
            except Exception:
                return None

        for slug, col_out in [
            ("linear_regressor", f"{pred_prefix}_linear"),
            ("rf_regressor", f"{pred_prefix}_rf"),
            ("gb_regressor", f"{pred_prefix}_gb"),
            ("histgb_regressor", f"{pred_prefix}_histgb"),
        ]:
            bundle = _safe_load(slug)
            if bundle:
                med = pd.Series(bundle.get("medians", {}))
                X = d.reindex(columns=bundle["features"]).replace([np.inf, -np.inf], np.nan).fillna(med).fillna(0.0)
                d[col_out] = bundle["model"].predict(X)

        hyb = _safe_load("hybrid_residual")
        if hyb and "physics_baseline" in d:
            med = pd.Series(hyb.get("medians", {}))
            X = d.reindex(columns=hyb["features"]).replace([np.inf, -np.inf], np.nan).fillna(med).fillna(0.0)
            d[f"{pred_prefix}_hybrid"] = d["physics_baseline"].values + hyb["model"].predict(
                X.assign(__physics_pred__=d["physics_baseline"].values)
            )

        iso = _safe_load("isolation_forest")
        if iso:
            med = pd.Series(iso.get("medians", {}))
            X = d.reindex(columns=iso["features"]).replace([np.inf, -np.inf], np.nan).fillna(med).fillna(0.0)
            raw_s = iso["model"].decision_function(X)
            d["anomaly_score"] = np.clip((0.15 - raw_s) / 0.35, 0.0, 1.0)
            d["anomaly_flag"] = iso["model"].predict(X) == -1

        hyb_col = f"{pred_prefix}_hybrid"
        rf_col = f"{pred_prefix}_rf"
        if hyb_col in d and rf_col in d:
            d["model_disagreement"] = np.abs(d[hyb_col] - d[rf_col])

        pred_ref = d.get(hyb_col, d.get(rf_col))
        if pred_ref is not None and target_col in d:
            if target_col == "junction_temp_c":
                d["pred_hybrid_tj_c"] = pred_ref
                d = run_cpdu_engine(d, window=cpdu_window, z_threshold=cpdu_z, p_min=cpdu_pmin, q_min=cpdu_qmin)
            else:
                d["cpdu_residual"] = d[target_col] - pred_ref
                check_cols = [c for c in ["ac_power_kw", "irradiance_wm2", "ambient_temp_c"] if c in d]
                q_val = np.clip(1.0 - d[check_cols].isna().mean(axis=1), 0.0, 1.0)
                out_frames = []
                for _, grp in d.groupby("inverter_id", sort=False):
                    g = grp.sort_values("timestamp").copy() if "timestamp" in grp else grp.copy()
                    rs = g["cpdu_residual"].rolling(max(cpdu_window * 2, 12), min_periods=4).std().fillna(0.8)
                    g["cpdu_z_score"] = g["cpdu_residual"].values / np.maximum(rs.values, 0.5)
                    g["cpdu_persistence_p"] = (np.abs(g["cpdu_z_score"]) > cpdu_z).astype(float).rolling(cpdu_window, min_periods=1).mean()
                    g["cpdu_quality_q"] = q_val.loc[g.index].values
                    g["cpdu_gate_open"] = (g["cpdu_persistence_p"] >= cpdu_pmin) & (g["cpdu_quality_q"] >= cpdu_qmin)
                    g["cpdu_state"] = np.select(
                        [
                            g["cpdu_gate_open"],
                            (g["cpdu_persistence_p"] >= cpdu_pmin) & (g["cpdu_quality_q"] < cpdu_qmin),
                            g["cpdu_quality_q"] < cpdu_qmin,
                            g["cpdu_persistence_p"] > 0.0,
                        ],
                        ["CONFIRMED_PERSISTENT_DEVIATION", "ABSTAIN_LOW_SENSOR_QUALITY", "SENSOR_QUALITY_WARNING", "TRANSIENT_DEVIATION"],
                        default="NOMINAL",
                    )
                    out_frames.append(g)
                d = pd.concat(out_frames, axis=0).sort_values(["timestamp", "inverter_id"]).reset_index(drop=True)
        return d, manifest

    return BACKEND_CACHE.get_or_set(cache_key, _compute)


def _filter_df(df: pd.DataFrame, asset_id: str | None = None, date_start: str | None = None, date_end: str | None = None) -> pd.DataFrame:
    d = df
    if asset_id and asset_id != "All Assets" and "inverter_id" in d:
        d = d[d["inverter_id"] == asset_id]
    if "timestamp" in d and d["timestamp"].notna().any():
        if date_start:
            d = d[d["timestamp"] >= pd.Timestamp(date_start, tz="UTC") if pd.Timestamp(date_start).tzinfo is None else pd.Timestamp(date_start)]
        if date_end:
            t_end = pd.Timestamp(date_end, tz="UTC") if pd.Timestamp(date_end).tzinfo is None else pd.Timestamp(date_end)
            d = d[d["timestamp"] <= t_end + pd.Timedelta(days=1)]
    return d


def get_executive_overview(dataset_id: str = "zenodo_17775544") -> dict[str, Any]:
    db = get_db()
    assets = db.fetch_table(Asset, limit=200)
    datasets = db.fetch_table(Dataset, limit=50)
    models = db.fetch_table(ModelRecord, limit=200)
    invs = db.fetch_table(Investigation, limit=200)
    dq = db.fetch_table(DataQualityEvent, limit=500)
    ha = db.fetch_table(HealthAssessment, limit=200)
    ev_recs = db.fetch_table(EvidenceRecord, limit=200)
    audits = db.fetch_table(AuditLog, limit=25)
    mod_execs = db.fetch_table(ModelExecution, limit=500)

    def _hist(items: list[dict[str, Any]], key: str, default: str = "UNKNOWN") -> list[dict[str, Any]]:
        counts: dict[str, int] = {}
        for it in items:
            k = str(it.get(key) or default)
            counts[k] = counts.get(k, 0) + 1
        return [{"name": k, "count": v} for k, v in sorted(counts.items(), key=lambda x: -x[1])]

    active_validated_assets = sum(1 for a in assets if a.get("asset_type") == "PV_INVERTER" and a.get("dataset_id") == "zenodo_17775544")
    approved_models = sum(1 for m in models if m.get("approval_status") == "APPROVED")
    ongoing_invs = sum(1 for i in invs if i.get("status") == "RUNNING")
    completed_invs = sum(1 for i in invs if i.get("status") == "COMPLETED")
    evidence_gaps = sum(1 for e in ev_recs if e.get("evidence_status") in ("INSUFFICIENT_EVIDENCE", "MODEL_NOT_APPLICABLE", "FURTHER_INVESTIGATION_REQUIRED"))

    recent_activity = []
    exec_count_by_inv: dict[str, int] = {}
    for me in mod_execs:
        iid = me.get("investigation_id")
        if iid:
            exec_count_by_inv[iid] = exec_count_by_inv.get(iid, 0) + (1 if me.get("applicable") else 0)
    ha_map = {h["investigation_id"]: h for h in ha}
    for inv in invs[:25]:
        h = ha_map.get(inv["id"], {})
        recent_activity.append({
            "timestamp": _clean_json_val(inv.get("completed_at") or inv.get("started_at")),
            "investigation_id": inv["id"],
            "asset_id": inv["asset_id"],
            "asset_type": inv.get("asset_type", "PV_INVERTER"),
            "dataset_id": inv["dataset_id"],
            "operating_mode": inv.get("operating_mode"),
            "status": inv.get("status"),
            "evidence_status": inv.get("evidence_status"),
            "executed_models": exec_count_by_inv.get(inv["id"], 0),
            "risk_tier": h.get("risk_tier", "N/A"),
            "risk_score": h.get("risk_score"),
        })

    return {
        "kpis": {
            "total_registered_assets": len(assets),
            "active_validated_assets": active_validated_assets,
            "registered_datasets": len(datasets),
            "available_models": len(models),
            "approved_models": approved_models,
            "ongoing_investigations": ongoing_invs,
            "completed_investigations": completed_invs,
            "outstanding_evidence_gaps": evidence_gaps,
            "data_quality_alerts": len(dq),
        },
        "distributions": {
            "assets_by_type": _hist(assets, "asset_type"),
            "datasets_by_provenance": _hist(datasets, "source_type"),
            "models_by_family": _hist(models, "category"),
            "models_by_lifecycle": _hist(models, "approval_status"),
            "investigations_by_status": _hist(invs, "evidence_status"),
            "quality_events_by_severity": _hist(dq, "severity"),
            "health_by_risk_tier": _hist(ha, "risk_tier"),
            "execution_applicable_counts": [
                {"name": "Executed (Applicable)", "count": sum(1 for m in mod_execs if m.get("applicable"))},
                {"name": "Blocked (MODEL_NOT_APPLICABLE)", "count": sum(1 for m in mod_execs if not m.get("applicable"))},
            ],
        },
        "recent_activity": recent_activity,
        "recent_audit": [
            {
                "id": a["id"],
                "timestamp": _clean_json_val(a.get("created_at")),
                "actor": a["actor"],
                "role": a["role"],
                "action": a["action"],
                "entity_type": a["entity_type"],
                "entity_id": a["entity_id"],
            }
            for a in audits
        ],
    }


def list_assets_enriched() -> dict[str, Any]:
    db = get_db()
    assets = db.fetch_table(Asset, limit=200)
    cfgs = {c["asset_id"]: c for c in db.fetch_table(AssetConfiguration, limit=200)}
    ha_list = db.fetch_table(HealthAssessment, limit=200)
    latest_ha: dict[str, dict[str, Any]] = {}
    for h in ha_list:
        if h["asset_id"] not in latest_ha:
            latest_ha[h["asset_id"]] = h
    models = db.fetch_table(ModelRecord, limit=200)

    rows = []
    coordinates_present = False
    for a in assets:
        cfg = cfgs.get(a["id"], {})
        extra = json.loads(cfg.get("parameters_json") or "{}")
        lat = extra.get("latitude")
        lon = extra.get("longitude")
        if lat is not None and lon is not None:
            coordinates_present = True
        ha = latest_ha.get(a["id"], {})
        ds_id = a.get("dataset_id")
        avail_models = sum(1 for m in models if m.get("dataset_id") == ds_id and m.get("approval_status") != "DEPRECATED")
        rows.append({
            "asset_id": a["id"],
            "asset_name": a["name"],
            "asset_type": a.get("asset_type", "PV_INVERTER"),
            "site_name": a.get("site_name"),
            "manufacturer": extra.get("manufacturer", "Unspecified (Public Dataset)"),
            "model_number": extra.get("model", "Unspecified (Public Dataset)"),
            "configuration_status": "CONFIGURED" if (cfg.get("rack_area_m2") or cfg.get("rth_jc_c_per_kw")) else "PARTIAL_CONFIG",
            "operational_status": a.get("status", "REGISTERED"),
            "dataset_id": ds_id,
            "model_availability": avail_models,
            "last_assessment": _clean_json_val(ha.get("created_at")),
            "risk_tier": ha.get("risk_tier", "NOT_ASSESSED"),
            "evidence_status": ha.get("evidence_status", "NO_INVESTIGATION"),
            "rack_area_m2": cfg.get("rack_area_m2"),
            "rated_power_kw": cfg.get("rated_power_kw"),
            "latitude": lat,
            "longitude": lon,
        })

    # Include unconfigured module placeholders cleanly
    return {
        "assets": rows,
        "coordinates_available": coordinates_present,
        "location_notice": (
            "Verified GPS coordinates found."
            if coordinates_present
            else "No verified latitude/longitude coordinates exist in Zenodo 17775544 or Synthetic Benchmark metadata. AEGIS does not fabricate site coordinates."
        ),
        "module_summaries": list_asset_module_summaries(),
    }


def get_asset_detail_bundle(asset_id: str) -> dict[str, Any]:
    db = get_db()
    a_rows = db.fetch_table(Asset, limit=1, filters={"id": asset_id})
    if not a_rows:
        raise ValueError(f"Asset `{asset_id}` not found.")
    asset = a_rows[0]
    cfg_rows = db.fetch_table(AssetConfiguration, limit=1, filters={"asset_id": asset_id})
    cfg = cfg_rows[0] if cfg_rows else {}
    ds_id = asset.get("dataset_id") or "zenodo_17775544"
    sigs = db.fetch_table(Signal, limit=200, filters={"dataset_id": ds_id})
    invs = db.fetch_table(Investigation, limit=50, filters={"asset_id": asset_id})
    mod_execs = db.fetch_table(ModelExecution, limit=100, filters={"asset_id": asset_id})
    ev_recs = db.fetch_table(EvidenceRecord, limit=50, filters={"asset_id": asset_id})
    ha_recs = db.fetch_table(HealthAssessment, limit=50, filters={"asset_id": asset_id})
    rep_recs = [r for r in db.fetch_table(ReportRecord, limit=50) if any(i["id"] == r["investigation_id"] for i in invs)]

    try:
        df, _ = compute_enriched_dataset(ds_id)
        d_sub = df[df["inverter_id"] == asset_id] if "inverter_id" in df else df
        prov_map = {s["signal_name"]: s["provenance"] for s in sigs}
        app = get_asset_module(asset.get("asset_type", "PV_INVERTER")).check_model_applicability(
            d_sub, asset_config=cfg, provenance_map=prov_map
        )
    except Exception:
        d_sub = pd.DataFrame()
        prov_map = {}
        app = []

    from engineering.derating import analyze_inverter_derating, compute_parameter_health_table
    der = analyze_inverter_derating(d_sub, asset_config=cfg, provenance_map=prov_map, dataset_id=ds_id)
    der_frame = der.pop("frame", pd.DataFrame())
    phealth = compute_parameter_health_table(der_frame if not der_frame.empty else d_sub, asset_config=cfg, provenance_map=prov_map, dataset_id=ds_id, applicability=app)

    return {
        "asset": asset,
        "configuration": cfg,
        "signals": sigs,
        "applicability": app,
        "parameter_health": phealth,
        "derating_summary": der,
        "model_executions": mod_execs,
        "investigations": invs,
        "evidence_records": ev_recs,
        "health_assessments": ha_recs,
        "reports": rep_recs,
    }


def get_performance_analytics(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
    max_points: int = 800,
) -> dict[str, Any]:
    df, manifest = compute_enriched_dataset(dataset_id)
    sub = _filter_df(df, asset_id=asset_id, date_start=date_start, date_end=date_end).copy()
    if sub.empty:
        return {"dataset_id": dataset_id, "provenance": manifest.get("source_type"), "row_count": 0, "unavailable_signals": list(df.columns)}

    # Check which signals actually exist with non-null observations
    available_cols = [c for c in sub.columns if sub[c].notna().any()]
    unavailable_signals = [
        c for c in ["dc_power_kw", "dc_voltage_v", "dc_current_a", "ac_voltage_v", "ac_current_a", "power_factor", "efficiency_pct", "heatsink_temp_c", "junction_temp_c"]
        if c not in available_cols
    ]

    # Server-side stratified stride downsampling for fast browser rendering
    step = max(1, len(sub) // max_points)
    ts_sample = sub.iloc[::step].copy()
    ts_cols = [c for c in [
        "timestamp", "inverter_id", "ac_power_kw", "dc_power_kw", "dc_voltage_v", "dc_current_a",
        "ac_voltage_v", "ac_current_a", "power_factor", "efficiency_pct", "irradiance_wm2", "ambient_temp_c",
        "pred_power_hybrid", "pred_power_rf", "cpdu_residual", "cpdu_z_score",
    ] if c in ts_sample.columns]

    # Daily / Weekly / Monthly generation aggregations
    daily, weekly, monthly = [], [], []
    if "timestamp" in sub and "ac_power_kw" in sub:
        for inv_id, grp in sub.groupby("inverter_id", sort=True):
            g = grp.sort_values("timestamp").copy()
            dt_h = g["timestamp"].diff().dt.total_seconds().fillna(300.0).clip(0, 3600.0) / 3600.0
            g["kwh"] = g["ac_power_kw"].clip(lower=0.0) * dt_h
            d_agg = g.set_index("timestamp")["kwh"].resample("D").sum().reset_index()
            for _, r in d_agg.iterrows():
                if r["kwh"] > 0:
                    daily.append({"date": r["timestamp"].strftime("%Y-%m-%d"), "inverter_id": inv_id, "energy_kwh": round(float(r["kwh"]), 2)})
            w_agg = g.set_index("timestamp")["kwh"].resample("W").sum().reset_index()
            for _, r in w_agg.iterrows():
                if r["kwh"] > 0:
                    weekly.append({"week": r["timestamp"].strftime("%Y-%m-%d"), "inverter_id": inv_id, "energy_kwh": round(float(r["kwh"]), 2)})
            m_agg = g.set_index("timestamp")["kwh"].resample("ME").sum().reset_index()
            for _, r in m_agg.iterrows():
                if r["kwh"] > 0:
                    monthly.append({"month": r["timestamp"].strftime("%Y-%m"), "inverter_id": inv_id, "energy_kwh": round(float(r["kwh"]), 2)})

    # Correlation matrix on numeric measurements
    corr_cols = [c for c in ["ac_power_kw", "dc_power_kw", "irradiance_wm2", "ambient_temp_c", "wind_speed_ms", "relative_humidity_pct", "heatsink_temp_c", "junction_temp_c"] if c in sub and sub[c].notna().sum() > 10]
    corr_matrix = []
    if len(corr_cols) >= 2:
        cm = sub[corr_cols].corr().round(3)
        for c1 in corr_cols:
            for c2 in corr_cols:
                corr_matrix.append({"x": c1, "y": c2, "corr": _clean_json_val(cm.loc[c1, c2])})

    # Per-inverter and per-regime comparison
    per_inverter = []
    for inv_id, grp in sub.groupby("inverter_id", sort=True):
        per_inverter.append({
            "inverter_id": inv_id,
            "rows": int(len(grp)),
            "mean_ac_kw": _clean_json_val(grp["ac_power_kw"].mean()) if "ac_power_kw" in grp else None,
            "p95_ac_kw": _clean_json_val(np.percentile(grp["ac_power_kw"].dropna(), 95)) if "ac_power_kw" in grp and grp["ac_power_kw"].notna().any() else None,
            "max_ac_kw": _clean_json_val(grp["ac_power_kw"].max()) if "ac_power_kw" in grp else None,
            "specific_yield_kw_m2": _clean_json_val(grp["specific_yield_kw_per_m2"].mean()) if "specific_yield_kw_per_m2" in grp else None,
        })

    regimes = []
    if "irradiance_wm2" in sub and "ac_power_kw" in sub:
        for name, mask in [
            ("Night / Low (<100 W/m²)", sub["irradiance_wm2"] < 100),
            ("Moderate (100-500 W/m²)", (sub["irradiance_wm2"] >= 100) & (sub["irradiance_wm2"] < 500)),
            ("High (>=500 W/m²)", sub["irradiance_wm2"] >= 500),
        ]:
            g = sub.loc[mask]
            if not g.empty:
                regimes.append({
                    "regime": name,
                    "count": int(len(g)),
                    "mean_ac_kw": _clean_json_val(g["ac_power_kw"].mean()),
                    "mean_residual": _clean_json_val(g["cpdu_residual"].abs().mean()) if "cpdu_residual" in g else None,
                })

    # Histograms (AC power & residuals)
    hist_power = []
    if "ac_power_kw" in sub and sub["ac_power_kw"].notna().any():
        cnts, edges = np.histogram(sub["ac_power_kw"].dropna().values, bins=20)
        hist_power = [{"bin": f"{edges[i]:.1f}-{edges[i+1]:.1f}", "count": int(cnts[i])} for i in range(len(cnts))]

    hist_resid = []
    if "cpdu_residual" in sub and sub["cpdu_residual"].notna().any():
        cnts, edges = np.histogram(sub["cpdu_residual"].dropna().values, bins=24)
        hist_resid = [{"bin": f"{edges[i]:.2f}", "count": int(cnts[i])} for i in range(len(cnts))]

    from engineering.derating import analyze_inverter_derating, compute_efficiency_analysis, predict_derating_horizon
    der_res = analyze_inverter_derating(sub, dataset_id=dataset_id)
    der_frame = der_res.pop("frame", sub)
    eff_res = compute_efficiency_analysis(sub, derating_frame=der_frame, dataset_id=dataset_id)
    pred_res = predict_derating_horizon(der_frame, dataset_id=dataset_id, asset_id=asset_id)

    # Enrich ts_sample columns cleanly with expected_ac_kw and derating_pct from der_frame
    if not der_frame.empty:
        ts_sample = der_frame.iloc[::step].copy()
        ts_cols = [c for c in [
            "timestamp", "inverter_id", "ac_power_kw", "expected_ac_kw", "derating_pct", "power_loss_kw",
            "dc_power_kw", "dc_voltage_v", "dc_current_a", "ac_voltage_v", "ac_current_a", "power_factor",
            "efficiency_pct", "irradiance_wm2", "ambient_temp_c", "pred_power_hybrid", "pred_power_rf",
            "cpdu_residual", "cpdu_z_score",
        ] if c in ts_sample.columns]

    return {
        "dataset_id": dataset_id,
        "provenance": manifest.get("source_type"),
        "row_count": int(len(sub)),
        "available_signals": available_cols,
        "unavailable_signals": unavailable_signals,
        "timeseries": _clean_records(ts_sample[ts_cols]),
        "daily_generation": daily,
        "weekly_generation": weekly,
        "monthly_generation": monthly,
        "correlation_columns": corr_cols,
        "correlation_matrix": corr_matrix,
        "per_inverter": per_inverter,
        "operating_regimes": regimes,
        "power_histogram": hist_power,
        "residual_histogram": hist_resid,
        "derating_summary": der_res,
        "derating_events": der_res.get("events", []),
        "efficiency_summary": {k: v for k, v in eff_res.items() if k != "timeseries"},
        "derating_prediction": pred_res,
    }


def get_thermal_intelligence(
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    date_start: str | None = None,
    date_end: str | None = None,
) -> dict[str, Any]:
    df, manifest = compute_enriched_dataset(dataset_id)
    sub = _filter_df(df, asset_id=asset_id, date_start=date_start, date_end=date_end).copy()
    db = get_db()
    sigs = {s["signal_name"]: s["provenance"] for s in db.fetch_table(Signal, limit=200, filters={"dataset_id": dataset_id})}
    rack = float(sub["rack_area_m2"].dropna().iloc[0]) if "rack_area_m2" in sub and sub["rack_area_m2"].notna().any() else None
    app = check_model_applicability(sub, asset_config={"rack_area_m2": rack, "fatigue_curve_available": False}, provenance_map=sigs)
    thermal_app = [a for a in app if a["model_family"] in ("thermal_rc_physics", "thermal_ml_hybrid_suite", "rainflow_igbt_fatigue")]

    models_db = db.fetch_table(ModelRecord, limit=100, filters={"dataset_id": dataset_id})
    thermal_models = []
    for m in models_db:
        if m.get("target_name") == "junction_temp_c":
            met = json.loads(m["metrics_json"])
            thermal_models.append({
                "model_id": m["id"],
                "name": m["name"],
                "category": m["category"],
                "provenance": m["target_provenance"],
                "mae": met.get("mae"),
                "rmse": met.get("rmse"),
                "r2": met.get("r2"),
                "pi_cov": met.get("pi90_coverage") or met.get("pi95_coverage") or met.get("pi80_coverage"),
                "limitations": m["limitations"],
                "lifecycle": m.get("approval_status", "REGISTERED"),
            })

    has_tj = "junction_temp_c" in sub and sub["junction_temp_c"].notna().any()
    has_hs = "heatsink_temp_c" in sub and sub["heatsink_temp_c"].notna().any()

    step = max(1, len(sub) // 600)
    t_cols = [c for c in ["timestamp", "inverter_id", "ambient_temp_c", "heatsink_temp_c", "junction_temp_c", "tj_physics_c", "pred_tj_rf", "pred_tj_gb", "pred_tj_hybrid", "model_disagreement", "cpdu_z_score"] if c in sub.columns]

    rainflow_summary: dict[str, Any] = {"status": "BLOCKED_MISSING_SIGNALS", "cycles": [], "reason": "Requires junction_temp_c telemetry."}
    fatigue_gate: dict[str, Any] = {"status": "BLOCKED_MISSING_FATIGUE_CURVE", "cumulative_damage": None, "rul_years": None}
    if has_tj:
        t_vals = sub["junction_temp_c"].dropna().values[:4000]
        cyc = extract_thermal_cycles_rainflow(t_vals)
        fatigue_gate = compute_igbt_fatigue(cyc, fatigue_curve_params=None)
        rainflow_summary = {
            "status": "COMPUTED_ON_SYNTHETIC_PROXY" if "synthetic" in str(manifest.get("source_type", "")).lower() else "COMPUTED",
            "cycle_count": int(len(cyc)),
            "max_delta_tj_c": round(float(cyc["range_c"].max()), 2) if not cyc.empty else 0.0,
            "cycles": _clean_records(cyc.head(300)),
        }

    return {
        "dataset_id": dataset_id,
        "provenance": manifest.get("source_type"),
        "junction_temp_supported": bool(has_tj),
        "heatsink_temp_supported": bool(has_hs),
        "thermal_applicability": thermal_app,
        "thermal_models": thermal_models,
        "timeseries": _clean_records(sub.iloc[::step][t_cols]) if t_cols else [],
        "rainflow": rainflow_summary,
        "fatigue_gate": fatigue_gate,
    }


def get_data_quality_centre(dataset_id: str = "zenodo_17775544", asset_id: str | None = None, signal_name: str | None = None) -> dict[str, Any]:
    db = get_db()
    datasets = db.fetch_table(Dataset, limit=50)
    signals = db.fetch_table(Signal, limit=250, filters={"dataset_id": dataset_id})
    dq_events = db.fetch_table(DataQualityEvent, limit=300, filters={"dataset_id": dataset_id})
    if asset_id and asset_id != "All Assets":
        dq_events = [e for e in dq_events if e.get("asset_id") in (asset_id, None)]

    df, manifest = compute_enriched_dataset(dataset_id)
    sub = _filter_df(df, asset_id=asset_id)

    miss_tbl = [
        {"signal": c, "missing_pct": round(float(sub[c].isna().mean() * 100.0), 3)}
        for c in sub.columns
        if c not in ("data_origin", "power_provenance", "weather_provenance")
    ]
    miss_tbl.sort(key=lambda x: -x["missing_pct"])

    # Asset x Signal missingness heatmap
    hm_cols = [c for c in ["ac_power_kw", "irradiance_wm2", "ambient_temp_c", "wind_speed_ms", "heatsink_temp_c", "junction_temp_c"] if c in sub]
    heatmap = []
    if hm_cols and "inverter_id" in sub:
        for inv, g in sub.groupby("inverter_id", sort=True):
            for c in hm_cols:
                heatmap.append({"asset": inv, "signal": c, "missing_pct": round(float(g[c].isna().mean() * 100.0), 3)})

    # Drift CUSUM/EWMA summary on selected signal
    sig_focus = signal_name if signal_name and signal_name in sub else ("ac_power_kw" if "ac_power_kw" in sub else (hm_cols[0] if hm_cols else None))
    channel_trace = []
    drift_summary = {}
    if sig_focus and not sub.empty:
        ch = sub.head(800).copy()
        rec = ch[sig_focus].rolling(7, min_periods=1, center=True).median()
        s_diff = ch[sig_focus].fillna(0.0) - ch[sig_focus].rolling(24, min_periods=1).median().fillna(0.0)
        dres = detect_drift_cusum_ewma(s_diff.values)
        drift_summary = {
            "signal": sig_focus,
            "ewma_flagged": dres["ewma_flagged_count"],
            "cusum_flagged": dres["cusum_flagged_count"],
            "change_points": len(dres["change_points"]),
        }
        for idx, (_, r) in enumerate(ch.iterrows()):
            channel_trace.append({
                "timestamp": _clean_json_val(r.get("timestamp")),
                "actual": _clean_json_val(r.get(sig_focus)),
                "reconstructed": _clean_json_val(rec.iloc[idx]),
                "cusum_max": _clean_json_val(dres["cusum_max_series"][idx]),
                "ewma": _clean_json_val(dres["ewma_series"][idx]),
            })

    return {
        "dataset_id": dataset_id,
        "datasets": datasets,
        "signals": signals,
        "quality_events": dq_events,
        "missingness": miss_tbl,
        "missingness_heatmap": heatmap,
        "drift_summary": drift_summary,
        "channel_trace": channel_trace,
        "weather_alignment": manifest.get("weather_alignment"),
    }


def get_model_comparison(dataset_id: str | None = None) -> dict[str, Any]:
    db = get_db()
    models = db.fetch_table(ModelRecord, limit=200, filters={"dataset_id": dataset_id} if dataset_id else None)
    rows = []
    dl_curves = []
    for m in models:
        met = json.loads(m["metrics_json"])
        card_p = ARTIFACTS_DIR / m["dataset_id"] / f"{m['id']}.card.json"
        card = json.loads(card_p.read_text(encoding="utf-8")) if card_p.exists() else {}
        rows.append({
            "model_id": m["id"],
            "name": m["name"],
            "version": m["version"],
            "category": m["category"],
            "asset_type": m.get("asset_type", "PV_INVERTER"),
            "dataset_id": m["dataset_id"],
            "target_name": m["target_name"] or "Unsupervised",
            "target_provenance": m["target_provenance"],
            "validation_protocol": m["validation_protocol"],
            "lifecycle": m.get("approval_status", "REGISTERED"),
            "mae": met.get("mae"),
            "rmse": met.get("rmse"),
            "r2": met.get("r2"),
            "bias": met.get("bias"),
            "loio_mean_mae": met.get("loio_mean_mae"),
            "loio_mae_by_asset": met.get("loio_mae_by_asset"),
            "per_asset_test_mae": met.get("per_asset_test_mae"),
            "regime_mae": met.get("regime_mae"),
            "pi_cov": met.get("pi90_coverage") or met.get("pi95_coverage") or met.get("pi80_coverage"),
            "train_s": met.get("train_s"),
            "inference_ms": met.get("inference_ms"),
            "artifact_size_kb": met.get("artifact_size_kb"),
            "param_count": met.get("param_count"),
            "accuracy": met.get("accuracy"),
            "macro_f1": met.get("macro_f1"),
            "artifact_path": m.get("artifact_path"),
            "artifact_checksum": m.get("artifact_checksum"),
            "limitations": m["limitations"],
            "features": json.loads(m.get("features_json") or "[]"),
            "feature_importance": card.get("feature_importance", {}),
        })
        if m["category"] == "Temporal Deep Learning" and card.get("loss_curves"):
            lc = card["loss_curves"]
            for ep, (tl, vl) in enumerate(zip(lc.get("train_mse", []), lc.get("val_mse", [])), 1):
                dl_curves.append({"model_id": m["id"], "name": m["name"], "dataset_id": m["dataset_id"], "epoch": ep, "train_mse": tl, "val_mse": vl})

    sel_reports = {}
    for ds_key in ("zenodo_17775544", "synthetic_pv_benchmark"):
        sp = MANIFESTS_DATA_DIR / f"model_selection_report_{ds_key}.json"
        if sp.exists():
            sel_reports[ds_key] = json.loads(sp.read_text(encoding="utf-8"))

    return {
        "models": rows,
        "dl_learning_curves": dl_curves,
        "selection_reports": sel_reports,
        "independent_validation": json.loads((MANIFESTS_DATA_DIR / "independent_validation_report.json").read_text(encoding="utf-8"))
        if (MANIFESTS_DATA_DIR / "independent_validation_report.json").exists()
        else {},
    }


def predict_with_model(
    model_id: str,
    dataset_id: str | None = None,
    asset_id: str | None = None,
    features_input: dict[str, float] | None = None,
    limit_rows: int = 200,
) -> dict[str, Any]:
    db = get_db()
    rows = db.fetch_table(ModelRecord, limit=1, filters={"id": model_id})
    if not rows:
        raise ValueError(f"Model `{model_id}` not found.")
    rm = rows[0]
    if rm.get("approval_status") == "DEPRECATED":
        raise PermissionError(f"Model `{model_id}` is DEPRECATED and blocked from inference.")

    art_p = Path(rm["artifact_path"]) if rm.get("artifact_path") else None
    if not art_p or not art_p.exists():
        raise FileNotFoundError(f"Artifact file missing for `{model_id}`.")
    expected_sha = rm.get("artifact_checksum")
    if expected_sha and _file_sha256(str(art_p)) != expected_sha:
        raise ValueError(f"SHA-256 integrity mismatch for `{model_id}`.")

    feats = json.loads(rm.get("features_json") or "[]")
    if features_input is not None:
        X = pd.DataFrame([{f: features_input.get(f, 0.0) for f in feats}])
        y_actual = None
    else:
        ds_use = dataset_id or rm["dataset_id"]
        df, _ = load_dataset_dataframe(ds_use)
        if asset_id and asset_id != "All Assets" and "inverter_id" in df:
            df = df[df["inverter_id"] == asset_id]
        sub = df.tail(limit_rows).copy()
        X = sub.reindex(columns=feats)
        y_actual = sub[rm["target_name"]].values if rm.get("target_name") and rm["target_name"] in sub else None

    if art_p.suffix == ".pt":
        raise ValueError("Direct tabular prediction expects .joblib regression/classification/anomaly artifacts; DL sequence evaluation is viewable in Model Lab.")

    bundle = joblib.load(art_p)
    med = pd.Series(bundle.get("medians", {}))
    X_clean = X.replace([np.inf, -np.inf], np.nan).fillna(med).fillna(0.0)

    if model_id.endswith("__physics_baseline"):
        if rm.get("target_name") == "ac_power_kw":
            preds = expected_pv_power_baseline(X_clean["irradiance_wm2"], X_clean["ambient_temp_c"], X_clean["rack_area_m2"])
        else:
            preds = thermal_rc_steady_state(
                X_clean["estimated_losses_kw"],
                heatsink_temp_c=X_clean["heatsink_temp_c"],
                ambient_temp_c=X_clean["ambient_temp_c"],
                irradiance_wm2=X_clean["irradiance_wm2"],
                allow_uncalibrated_demo=True,
            )["tj_c"]
    elif model_id.endswith("__hybrid_residual"):
        if rm.get("target_name") == "ac_power_kw":
            pb = expected_pv_power_baseline(X_clean["irradiance_wm2"], X_clean["ambient_temp_c"], X_clean["rack_area_m2"])
        else:
            pb = thermal_rc_steady_state(
                X_clean["estimated_losses_kw"],
                heatsink_temp_c=X_clean["heatsink_temp_c"],
                ambient_temp_c=X_clean["ambient_temp_c"],
                irradiance_wm2=X_clean["irradiance_wm2"],
                allow_uncalibrated_demo=True,
            )["tj_c"]
        preds = pb + bundle["model"].predict(X_clean.assign(__physics_pred__=pb))
    elif model_id.endswith("__quantile_gb"):
        preds = bundle["q50"].predict(X_clean)
    elif model_id.endswith("__gpr_regressor"):
        Xs = bundle["model"].named_steps["scaler"].transform(X_clean)
        preds, _ = bundle["model"].named_steps["gpr"].predict(Xs, return_std=True)
    elif "classifier" in model_id:
        idx_p = bundle["model"].predict(X_clean).ravel()
        lbls = bundle.get("labels", [])
        preds = np.asarray([lbls[int(i)] if int(i) < len(lbls) else str(i) for i in idx_p], dtype=object)
    else:
        preds = bundle["model"].predict(X_clean)

    out_rows = []
    for i in range(len(preds)):
        item = {"index": i, "predicted": _clean_json_val(preds[i]) if not isinstance(preds[i], str) else str(preds[i])}
        if y_actual is not None:
            item["actual"] = _clean_json_val(y_actual[i])
        out_rows.append(item)

    return {
        "model_id": model_id,
        "target_name": rm.get("target_name"),
        "target_provenance": rm.get("target_provenance"),
        "count": len(out_rows),
        "predictions": out_rows,
    }


def get_aegmo_overview(dataset_id: str = "zenodo_17775544", asset_id: str | None = None) -> dict[str, Any]:
    df, manifest = compute_enriched_dataset(dataset_id)
    sub = _filter_df(df, asset_id=asset_id)
    db = get_db()
    prov_map = {s["signal_name"]: s["provenance"] for s in db.fetch_table(Signal, limit=200, filters={"dataset_id": dataset_id})}
    rack = float(sub["rack_area_m2"].dropna().iloc[0]) if "rack_area_m2" in sub and sub["rack_area_m2"].notna().any() else None
    app = check_model_applicability(sub, asset_config={"rack_area_m2": rack, "fatigue_curve_available": False}, provenance_map=prov_map)
    voi = rank_value_of_information(app)

    pub_ab = json.loads((MANIFESTS_DATA_DIR / "public_ablation_b0_b8.json").read_text(encoding="utf-8")) if (MANIFESTS_DATA_DIR / "public_ablation_b0_b8.json").exists() else []
    syn_ab = json.loads((MANIFESTS_DATA_DIR / "synthetic_ablation_b0_b8.json").read_text(encoding="utf-8")) if (MANIFESTS_DATA_DIR / "synthetic_ablation_b0_b8.json").exists() else []

    return {
        "dataset_id": dataset_id,
        "provenance": manifest.get("source_type"),
        "capability_registry": MODEL_CAPABILITY_REGISTRY,
        "applicability_matrix": app,
        "value_of_information": voi,
        "ablation_public": pub_ab,
        "ablation_synthetic": syn_ab,
        "ablation_audit_note": (
            "Independent Non-Oracle Methodology Verified: Track A & Track C variants B0–B8 evaluate strictly from observable telemetry "
            "(CPDU residual/quality, rolling MAD spike isolation, smoothed residual drift slope, and 2-step persistence hysteresis). "
            "B7 and B8 have NO oracle dependency on ground-truth masks (`true_sf`/`true_deg`). Remaining unsupported drift cases in synthetic Track C reflect genuine ramp-vs-step ambiguity."
        ),
        "voi_methodology_note": (
            "VOI Heuristic Triage Formula (NOT empirical dollar value): "
            "voi_score = 0.45 * (models_unlocked / total_blocked_models) + 0.35 * impact_weight + 0.20 * feasibility_weight."
        ),
    }


def run_live_investigation(
    payload: dict[str, Any],
    initiated_by: str,
    on_step: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    db = get_db()
    asset_type = payload.get("asset_type", "PV_INVERTER")
    dataset_id = payload["dataset_id"]
    asset_id = payload["asset_id"]
    if asset_type != "PV_INVERTER":
        mod = get_asset_module(asset_type)
        raise ValueError(f"{asset_type} module is in `{mod.get_module_status()}` state; PV inverter execution is isolated and blocked.")

    df, _ = load_dataset_dataframe(dataset_id)
    sub = _filter_df(df, asset_id=asset_id, date_start=payload.get("date_start"), date_end=payload.get("date_end")).copy()
    if payload.get("signal_subset"):
        keep = list({"timestamp", "inverter_id", "data_origin", "rack_area_m2"}.union(payload["signal_subset"]).intersection(sub.columns))
        sub = sub[keep]

    orch = InvestigationOrchestrator(db=db)
    res = orch.run_investigation(
        df_asset=sub,
        asset_id=asset_id,
        dataset_id=dataset_id,
        asset_type=asset_type,
        objective=payload.get("objective", "Comprehensive asset health & AEGMO investigation"),
        operating_mode=payload.get("operating_mode", "Public Historical Data"),
        initiated_by=initiated_by,
        max_steps=int(payload.get("max_steps", 12)),
        cpdu_window=int(payload.get("cpdu_window", 12)),
        cpdu_z=float(payload.get("cpdu_z", 2.5)),
        cpdu_pmin=float(payload.get("cpdu_pmin", 0.5)),
        cpdu_qmin=float(payload.get("cpdu_qmin", 0.7)),
        on_step_callback=on_step,
    )
    BACKEND_CACHE.invalidate("overview")
    return res


def get_reliability_dashboard(dataset_id: str = "zenodo_17775544", asset_id: str | None = None) -> dict[str, Any]:
    db = get_db()
    ha_rows = db.fetch_table(HealthAssessment, limit=200)
    invs = {i["id"]: i for i in db.fetch_table(Investigation, limit=200)}
    filtered_ha = [h for h in ha_rows if invs.get(h["investigation_id"], {}).get("dataset_id") == dataset_id]
    if asset_id and asset_id != "All Assets":
        filtered_ha = [h for h in filtered_ha if h["asset_id"] == asset_id]

    df, manifest = compute_enriched_dataset(dataset_id)
    sub = _filter_df(df, asset_id=asset_id)

    # Monte-Carlo uncertainty & sensitivity on expected power baseline
    unc = None
    if {"irradiance_wm2", "ambient_temp_c"}.issubset(sub.columns) and not sub.empty:
        area = float(sub["rack_area_m2"].dropna().iloc[0]) if "rack_area_m2" in sub and sub["rack_area_m2"].notna().any() else 100.0
        nom_g = float(sub["irradiance_wm2"].replace(0, np.nan).mean() or 500.0)
        nom_t = float(sub["ambient_temp_c"].mean() or 25.0)
        unc = uncertainty_and_sensitivity_analysis(
            eval_fn=lambda inp: float(expected_pv_power_baseline([inp["irradiance_wm2"]], [inp["ambient_temp_c"]], [area])[0]),
            nominal_inputs={"irradiance_wm2": nom_g, "ambient_temp_c": nom_t},
            std_inputs={"irradiance_wm2": 40.0, "ambient_temp_c": 2.0},
            n_mc=250,
        )

    th = get_thermal_intelligence(dataset_id=dataset_id, asset_id=asset_id)
    return {
        "dataset_id": dataset_id,
        "provenance": manifest.get("source_type"),
        "health_assessments": filtered_ha,
        "rainflow": th["rainflow"],
        "fatigue_gate": th["fatigue_gate"],
        "monte_carlo_uncertainty": unc,
        "weibull_survival_supported": False,
        "weibull_reason": "No verified field time-to-failure history exists in public datasets; Weibull / calibrated RUL estimation is blocked.",
        "synthetic_sandboxes": {
            "transformer": _clean_records(simulate_transformer_cpdu()),
            "bess": _clean_records(simulate_bess_cpdu()),
        }
        if dataset_id == "synthetic_pv_benchmark"
        else None,
    }


def get_engineering_library() -> dict[str, Any]:
    pv_mod = get_asset_module("PV_INVERTER")
    tx_mod = get_asset_module("POWER_TRANSFORMER")
    bess_mod = get_asset_module("BESS")
    return {
        "library_version": ENGINEERING_LIB_VERSION,
        "asset_classes": ASSET_CLASS_REGISTRY,
        "pv_inverter_models": MODEL_CAPABILITY_REGISTRY,
        "pv_inverter_specs": {"signals": pv_mod.get_supported_signals(), "parameters": pv_mod.get_required_parameters()},
        "transformer_specs": {"status": tx_mod.get_module_status(), "engine_readiness": getattr(tx_mod, "get_engine_readiness", tx_mod.get_module_status)(), "signals": tx_mod.get_supported_signals(), "parameters": tx_mod.get_required_parameters(), "models": tx_mod.get_available_models()},
        "bess_specs": {"status": bess_mod.get_module_status(), "engine_readiness": getattr(bess_mod, "get_engine_readiness", bess_mod.get_module_status)(), "signals": bess_mod.get_supported_signals(), "parameters": bess_mod.get_required_parameters(), "models": bess_mod.get_available_models()},
    }


def generate_and_persist_report(investigation_id: str, report_type: str, fmt: str, actor: str) -> dict[str, Any]:
    db = get_db()
    payload = build_investigation_report_payload(investigation_id, report_type=report_type, db=db)
    rep_id = f"RPT-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ext = fmt.lower()
    fname = f"{rep_id}_{investigation_id}.{ext}"
    fpath = REPORTS_DIR / fname

    if ext == "pdf":
        data = export_report_pdf_bytes(payload)
    elif ext == "xlsx":
        data = export_report_excel_bytes(payload)
    elif ext == "csv":
        data = export_report_csv_bytes(payload)
    elif ext == "json":
        data = json.dumps(payload, indent=2, default=str).encode("utf-8")
    else:
        raise ValueError(f"Unsupported format: {fmt}")

    fpath.write_bytes(data)
    db.register_report(rep_id, investigation_id, report_type, ext.upper(), str(fpath), actor)
    return {"report_id": rep_id, "file_name": fname, "format": ext, "size_bytes": len(data), "payload": payload}

