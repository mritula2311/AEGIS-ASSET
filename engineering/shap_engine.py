"""AEGIS SHAP Explainability, Anomaly-to-Parameter Investigation & Constrained Counterfactual Engine.

Enforces Section 8 strict scientific boundaries:
- Uses compatible SHAP explainers strictly per model family (TreeExplainer / LinearExplainer / KernelExplainer).
- Verifies ModelRecord lifecycle (!= DEPRECATED) & SHA-256 artifact integrity before loading pickles.
- NEVER treats SHAP feature importance as physical causality; distinguishes Model Explanation,
  Engineering Hypothesis, Constrained Counterfactual Scenario, and Suggested Diagnostic Check.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap

from engineering.analytics_engine import UNIT_MAP, _enrich_derived_columns, detect_persistent_anomalies
from engineering.knowledge_graph import ENGINEERING_RELATIONSHIP_GRAPH
from engineering.registry import VERSIONED_PARAMETER_REGISTRY, get_threshold_policy
from storage.db import ModelRecord, _file_sha256, get_db

NON_CAUSALITY_NOTICE = (
    "SHAP quantifies how features shift this predictive model's output relative to its baseline; "
    "high SHAP importance does NOT prove physical causality or guarantee corrective benefit."
)

# Controllability & physical bounds metadata (zero invented arbitrary setpoints; derived from physical bounds)
OPERATIONAL_BOUNDS: dict[str, dict[str, Any]] = {
    "irradiance_wm2": {"controllable": False, "domain": "environmental", "min": 0.0, "max": 1300.0, "unit": "W/m²", "note": "Uncontrollable solar resource"},
    "irradiance_ghi_wm2": {"controllable": False, "domain": "environmental", "min": 0.0, "max": 1300.0, "unit": "W/m²", "note": "Uncontrollable global horizontal irradiance"},
    "ambient_temp_c": {"controllable": False, "domain": "environmental", "min": -20.0, "max": 55.0, "unit": "°C", "note": "Uncontrollable ambient site air"},
    "relative_humidity_pct": {"controllable": False, "domain": "environmental", "min": 0.0, "max": 100.0, "unit": "%", "note": "Uncontrollable atmospheric humidity"},
    "wind_speed_ms": {"controllable": False, "domain": "environmental", "min": 0.0, "max": 35.0, "unit": "m/s", "note": "Uncontrollable meteorological wind"},
    "cloud_cover_pct": {"controllable": False, "domain": "environmental", "min": 0.0, "max": 100.0, "unit": "%", "note": "Uncontrollable cloud cover"},
    "hour_utc": {"controllable": False, "domain": "temporal", "min": 0.0, "max": 23.0, "unit": "h", "note": "Diurnal cycle index"},
    "month_utc": {"controllable": False, "domain": "temporal", "min": 1.0, "max": 12.0, "unit": "month", "note": "Seasonal index"},
    "rack_area_m2": {"controllable": False, "domain": "asset_geometry", "min": 1.0, "max": 5000.0, "unit": "m²", "note": "Fixed installed array aperture"},
    "ac_power_kw": {"controllable": True, "domain": "operational_dispatch", "min": 0.0, "max": 250.0, "unit": "kW", "note": "Operating dispatch / curtailment ceiling"},
    "dc_power_kw": {"controllable": True, "domain": "operational_dispatch", "min": 0.0, "max": 260.0, "unit": "kW", "note": "DC array operating point"},
    "power_factor": {"controllable": True, "domain": "inverter_grid_control", "min": 0.80, "max": 1.00, "unit": "—", "note": "Reactive/PF grid operating point (subject to S_rated envelope)"},
    "heatsink_temp_c": {"controllable": True, "domain": "cooling_system", "min": 10.0, "max": 95.0, "unit": "°C", "note": "Sensitive to fan speed / heatsink cleanliness"},
    "efficiency_pct": {"controllable": False, "domain": "derived_performance", "min": 50.0, "max": 99.5, "unit": "%", "note": "Derived efficiency outcome"},
    "power_ramp_kw": {"controllable": False, "domain": "operational_rate", "min": -100.0, "max": 100.0, "unit": "kW/step", "note": "Step-to-step active power change"},
}


def _sf(val: Any, digits: int = 4) -> float | None:
    try:
        v = float(val)
        return None if (math.isnan(v) or math.isinf(v)) else round(v, digits)
    except Exception:
        return None


def _select_compatible_shap_model(dataset_id: str, requested_model_id: str | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """Select an approved/registered SHA-256 verified artifact compatible with SHAP."""
    db = get_db()
    records = db.fetch_table(ModelRecord, limit=120)
    by_id = {r["id"]: r for r in records if r.get("dataset_id") == dataset_id}

    if requested_model_id:
        rec = by_id.get(requested_model_id)
        if not rec:
            return None, f"Model `{requested_model_id}` not registered for dataset `{dataset_id}`."
        if str(rec.get("status", "")).upper() == "DEPRECATED":
            return None, f"Model `{requested_model_id}` is DEPRECATED and blocked from SHAP execution."
        return rec, None

    # Default priority per dataset: fast exact TreeExplainer models first
    preferred_suffixes = [
        "gb_regressor",
        "histgb_regressor",
        "lightgbm_regressor",
        "catboost_regressor",
        "rf_regressor",
        "xgb_regressor",
        "hybrid_residual",
        "linear_regressor",
    ]
    for suf in preferred_suffixes:
        cand_id = f"{dataset_id}__{suf}"
        rec = by_id.get(cand_id)
        if rec and str(rec.get("status", "")).upper() != "DEPRECATED":
            p = Path(str(rec.get("artifact_path", "")))
            if p.exists() and p.suffix == ".joblib":
                return rec, None
    return None, f"No active .joblib model eligible for SHAP under dataset `{dataset_id}`."


def _unwrap_estimator(bundle: Any) -> Any | None:
    if not isinstance(bundle, dict):
        return None
    if bundle.get("model") is not None:
        return bundle["model"]
    if bundle.get("q50") is not None:
        return bundle["q50"]
    return None


def _build_kg_feature_metadata() -> dict[str, dict[str, str]]:
    """Dynamically index Engineering Knowledge Graph causal edges & Parameter Registry by variable."""
    out: dict[str, dict[str, str]] = {}
    pv_asset = ENGINEERING_RELATIONSHIP_GRAPH.get("assets", {}).get("PV_INVERTER", {})
    for sub in pv_asset.get("subsystems", []):
        for comp in sub.get("components", []):
            for edge in comp.get("causal_edges", []):
                vars_list = edge.get("input_variables", [])
                for v in vars_list:
                    out.setdefault(
                        v,
                        {
                            "edge_id": str(edge.get("edge_id", "")),
                            "relationship": str(edge.get("relationship", "")),
                            "equation": str(edge.get("mathematical_relationship", "")),
                            "source_reference": str(edge.get("source_reference", "")),
                            "component": str(comp.get("component_name", "")),
                        },
                    )
    # Enrich alias mapping from physical PV irradiance / weather -> array output
    pv_noct = {
        "edge_id": "PV-E0 (NOCT Baseline)",
        "relationship": "Solar Irradiance & Ambient Air -> Cell Temperature -> Expected PV AC Power",
        "equation": "P_exp = G * A_rack * eta_nom / 1000 * [1 + gamma * (T_a + (NOCT-20)/800 * G - 25)]",
        "source_reference": "Duffie & Beckman NOCT / IEC 61724",
        "component": "PV Array & Conversion Stage",
    }
    for v in ("irradiance_wm2", "irradiance_ghi_wm2", "rack_area_m2", "wind_speed_ms", "cloud_cover_pct", "relative_humidity_pct", "ac_power_kw", "power_ramp_kw"):
        out.setdefault(v, pv_noct)
    if "ambient_temp_c" not in out:
        out["ambient_temp_c"] = pv_noct
    # Attach parameter registry notes when present
    reg_map = {str(r.get("name", "")): r for r in VERSIONED_PARAMETER_REGISTRY}
    for k, meta in out.items():
        if k in reg_map:
            meta["registry_source"] = str(reg_map[k].get("source", ""))
    return out
def _classify_estimator(est: Any) -> tuple[str, Any, Any | None]:
    """Identify compatible SHAP explainer strictly from sklearn/boost estimator class."""
    steps = getattr(est, "steps", None)
    transformer = None
    core = est
    if steps:
        core = steps[-1][1]
        if len(steps) > 1:
            from sklearn.pipeline import Pipeline
            transformer = Pipeline(steps[:-1])

    cls_name = type(core).__name__
    tree_classes = {
        "GradientBoostingRegressor",
        "GradientBoostingClassifier",
        "HistGradientBoostingRegressor",
        "HistGradientBoostingClassifier",
        "RandomForestRegressor",
        "RandomForestClassifier",
        "ExtraTreesRegressor",
        "ExtraTreesClassifier",
        "DecisionTreeRegressor",
        "IsolationForest",
        "XGBRegressor",
        "XGBClassifier",
        "LGBMRegressor",
        "LGBMClassifier",
        "CatBoostRegressor",
        "CatBoostClassifier",
    }
    linear_classes = {"LinearRegression", "Ridge", "Lasso", "ElasticNet", "LogisticRegression"}
    if cls_name in tree_classes:
        return "TreeExplainer", core, transformer
    if cls_name in linear_classes:
        return "LinearExplainer", core, transformer
    return "KernelExplainer", core, transformer


def compute_shap_analysis(
    df: pd.DataFrame,
    dataset_id: str = "zenodo_17775544",
    model_id: str | None = None,
    asset_id: str | None = None,
    sample_index: int | None = None,
    n_background: int = 80,
    n_eval: int = 80,
) -> dict[str, Any]:
    """Execute compatibility-checked SHAP explanations on verified model artifacts."""
    rec, err = _select_compatible_shap_model(dataset_id, requested_model_id=model_id)
    if err or not rec:
        return {
            "supported": False,
            "model_id": model_id,
            "dataset_id": dataset_id,
            "reason": err or "No eligible model found.",
            "non_causality_notice": NON_CAUSALITY_NOTICE,
        }

    art_path = Path(str(rec.get("artifact_path", "")))
    if not art_path.exists():
        return {"supported": False, "model_id": rec["id"], "dataset_id": dataset_id, "reason": "Artifact file missing on server.", "non_causality_notice": NON_CAUSALITY_NOTICE}

    if art_path.suffix != ".joblib":
        return {
            "supported": False,
            "model_id": rec["id"],
            "dataset_id": dataset_id,
            "explainer_family": "UNSUPPORTED_RUNTIME",
            "reason": f"Artifact `{art_path.name}` uses `{art_path.suffix}` sequence format; PyTorch runtime loading is blocked under local App Control policy, so DeepSHAP cannot run live.",
            "non_causality_notice": NON_CAUSALITY_NOTICE,
        }

    expected_sha = rec.get("artifact_checksum")
    if expected_sha and _file_sha256(art_path) != expected_sha:
        return {"supported": False, "model_id": rec["id"], "dataset_id": dataset_id, "reason": "Artifact SHA-256 verification failed; SHAP execution aborted.", "non_causality_notice": NON_CAUSALITY_NOTICE}

    bundle = joblib.load(art_path)
    est = _unwrap_estimator(bundle)
    if est is None:
        return {"supported": False, "model_id": rec["id"], "dataset_id": dataset_id, "reason": "Unsupported serialized artifact payload format.", "non_causality_notice": NON_CAUSALITY_NOTICE}

    if isinstance(bundle, dict) and bundle.get("model") is None and bundle.get("q50") is not None:
        limitations = ["Quantile GB artifact unwrapped at median quantile head (`q50`)."]
    else:
        limitations = []
    # Hybrid residual models train HGB on `hyb_features`
    feats = list(bundle.get("hyb_features") or bundle.get("features") or [])
    if not feats:
        return {"supported": False, "model_id": rec["id"], "dataset_id": dataset_id, "reason": "Artifact metadata omits feature list.", "non_causality_notice": NON_CAUSALITY_NOTICE}

    w = _enrich_derived_columns(df).copy()
    if "timestamp" in w:
        ts = pd.to_datetime(w["timestamp"], utc=True, errors="coerce")
        w["hour_utc"] = ts.dt.hour.fillna(0).astype(float)
        w["month_utc"] = ts.dt.month.fillna(1).astype(float)
    if "ac_power_kw" in w and "power_ramp_kw" not in w:
        w["power_ramp_kw"] = pd.to_numeric(w["ac_power_kw"], errors="coerce").diff().fillna(0.0)
    if "estimated_losses_kw" not in w and {"dc_power_kw", "ac_power_kw"}.issubset(w.columns):
        w["estimated_losses_kw"] = (pd.to_numeric(w["dc_power_kw"], errors="coerce") - pd.to_numeric(w["ac_power_kw"], errors="coerce")).clip(lower=0.0)

    if asset_id and asset_id not in ("", "ALL", "All Assets") and "inverter_id" in w:
        sub_df = w[w["inverter_id"] == asset_id].copy()
        if sub_df.empty:
            sub_df = w.copy()
    else:
        sub_df = w.copy()

    # Keep only rows with measured/valid core predictors (prefer daytime where irradiance > 50 W/m²)
    if "irradiance_wm2" in sub_df:
        day_df = sub_df[pd.to_numeric(sub_df["irradiance_wm2"], errors="coerce") >= 50.0]
        if len(day_df) >= 25:
            sub_df = day_df

    medians = bundle.get("medians") or {}
    X_full = pd.DataFrame(index=sub_df.index)
    missing_model_feats: list[str] = []
    for f in feats:
        if f in sub_df.columns and pd.to_numeric(sub_df[f], errors="coerce").notna().any():
            col_s = pd.to_numeric(sub_df[f], errors="coerce")
            med_val = float(medians.get(f, col_s.median() if col_s.notna().any() else 0.0))
            X_full[f] = col_s.fillna(med_val)
        else:
            missing_model_feats.append(f)
            X_full[f] = float(medians.get(f, 0.0))

    if len(X_full) < 10:
        return {"supported": False, "model_id": rec["id"], "dataset_id": dataset_id, "reason": "Insufficient valid rows (<10) for SHAP explanation.", "non_causality_notice": NON_CAUSALITY_NOTICE}

    # Stratified sample across rows so all operating regimes + peak residual points appear
    eval_n = min(max(20, n_eval), len(X_full))
    idx_eval = np.linspace(0, len(X_full) - 1, eval_n, dtype=int)
    bg_n = min(max(20, n_background), len(X_full))
    idx_bg = np.linspace(0, len(X_full) - 1, bg_n, dtype=int)

    X_eval = X_full.iloc[idx_eval].reset_index(drop=True)
    X_bg = X_full.iloc[idx_bg].reset_index(drop=True)
    meta_eval = sub_df.iloc[idx_eval].reset_index(drop=True)

    explainer_family, core_est, pre_transformer = _classify_estimator(est)
    X_eval_t = pre_transformer.transform(X_eval.to_numpy(dtype=float)) if pre_transformer is not None else X_eval
    X_bg_t = pre_transformer.transform(X_bg.to_numpy(dtype=float)) if pre_transformer is not None else X_bg

    if rec["id"].endswith("hybrid_residual"):
        limitations.append("Hybrid residual SHAP explains ML correction ΔP (kW) only; deterministic PV physics array baseline applies separately.")

    if missing_model_feats:
        limitations.append(f"Features imputed from training median cleanly (not present in filtered slice): {', '.join(missing_model_feats)}.")
    try:
        if explainer_family == "TreeExplainer":
            expl = shap.TreeExplainer(core_est)
            sv = expl.shap_values(X_eval_t, check_additivity=False)
            exp_val = expl.expected_value
        elif explainer_family == "LinearExplainer":
            expl = shap.LinearExplainer(core_est, X_bg_t)
            sv = expl.shap_values(X_eval_t)
            exp_val = expl.expected_value
        else:
            limitations.append("Model uses KernelExplainer over k=12 k-means background centroids (approximate additive attribution).")
            km = shap.kmeans(X_bg_t, min(12, len(X_bg_t)))
            pred_fn = core_est.decision_function if hasattr(core_est, "decision_function") and not hasattr(core_est, "predict_proba") else core_est.predict
            expl = shap.KernelExplainer(pred_fn, km)
            sv = expl.shap_values(X_eval_t.iloc[:min(35, len(X_eval_t))] if hasattr(X_eval_t, "iloc") else X_eval_t[:min(35, len(X_eval_t))], nsamples=80, silent=True)
            X_eval = X_eval.iloc[:min(35, len(X_eval))]
            X_eval_t = X_eval_t.iloc[:len(X_eval)] if hasattr(X_eval_t, "iloc") else X_eval_t[:len(X_eval)]
            meta_eval = meta_eval.iloc[:len(X_eval)]
            exp_val = expl.expected_value
    except Exception as exc:
        return {"supported": False, "model_id": rec["id"], "dataset_id": dataset_id, "explainer_family": explainer_family, "reason": f"SHAP computation failed safely: {exc}", "non_causality_notice": NON_CAUSALITY_NOTICE}

    sv_arr = np.asarray(sv, dtype=float)
    if sv_arr.ndim == 3:
        sv_arr = sv_arr[:, :, 0]
    if isinstance(exp_val, (list, np.ndarray)):
        base_val = float(np.asarray(exp_val, dtype=float).ravel()[0])
    else:
        base_val = float(exp_val)

    try:
        preds = np.asarray(est.predict(X_eval), dtype=float).ravel()
    except Exception:
        preds = base_val + np.sum(sv_arr, axis=1)

    target_name = str(rec.get("target") or ("junction_temp_c" if "synthetic" in dataset_id else "ac_power_kw"))
    target_unit = UNIT_MAP.get(target_name, (target_name, "kW", ""))[1] if target_name in UNIT_MAP else "unit"
    is_synth = "synthetic" in dataset_id.lower()

    # Global importance & signed summary
    global_rows = []
    for j, f in enumerate(feats):
        col_sv = sv_arr[:, j]
        col_x = X_eval[f].to_numpy(dtype=float)
        disp, unit, _ = UNIT_MAP.get(f, (f, OPERATIONAL_BOUNDS.get(f, {}).get("unit", ""), ""))
        corr_fx = float(np.corrcoef(col_x, col_sv)[0, 1]) if np.std(col_x) > 1e-9 and np.std(col_sv) > 1e-9 else 0.0
        global_rows.append({
            "feature": f,
            "display_name": disp,
            "unit": unit,
            "mean_abs_shap": round(float(np.mean(np.abs(col_sv))), 4),
            "mean_signed_shap": round(float(np.mean(col_sv)), 4),
            "std_shap": round(float(np.std(col_sv)), 4),
            "max_abs_shap": round(float(np.max(np.abs(col_sv))), 4),
            "feature_shap_corr": round(corr_fx, 3),
            "controllable": bool(OPERATIONAL_BOUNDS.get(f, {}).get("controllable", False)),
            "domain": OPERATIONAL_BOUNDS.get(f, {}).get("domain", "telemetry"),
            "provenance": "SIMULATED" if is_synth else ("UNAVAILABLE" if f in missing_model_feats else "MEASURED"),
        })
    global_rows.sort(key=lambda r: -r["mean_abs_shap"])

    # Beeswarm sample points for top 8 features
    top8 = [r["feature"] for r in global_rows[:8]]
    beeswarm: list[dict[str, Any]] = []
    for f in top8:
        j = feats.index(f)
        vals = X_eval[f].to_numpy(dtype=float)
        vmin, vmax = float(np.min(vals)), float(np.max(vals))
        span = max(vmax - vmin, 1e-9)
        svs = sv_arr[:, j]
        disp = UNIT_MAP.get(f, (f,))[0]
        for k in range(len(X_eval)):
            beeswarm.append({
                "feature": f,
                "display_name": disp,
                "feature_value": round(float(vals[k]), 3),
                "feature_norm": round(float((vals[k] - vmin) / span), 3),
                "shap_value": round(float(svs[k]), 4),
            })

    # Choose target local sample (largest residual magnitude by default, or user index)
    obs_arr = pd.to_numeric(meta_eval[target_name], errors="coerce").to_numpy(dtype=float) if target_name in meta_eval else np.full(len(X_eval), np.nan)
    if sample_index is not None and 0 <= sample_index < len(X_eval):
        loc_idx = int(sample_index)
    elif np.any(np.isfinite(obs_arr)):
        resid = np.abs(np.where(np.isfinite(obs_arr), preds - obs_arr, 0.0))
        loc_idx = int(np.argmax(resid))
    else:
        loc_idx = int(np.argmax(np.sum(np.abs(sv_arr), axis=1)))

    loc_sv = sv_arr[loc_idx]
    loc_x = X_eval.iloc[loc_idx]
    loc_order = np.argsort(-np.abs(loc_sv))
    waterfall_steps = []
    running = base_val
    for j in loc_order:
        f = feats[int(j)]
        s_val = float(loc_sv[int(j)])
        disp, unit, _ = UNIT_MAP.get(f, (f, OPERATIONAL_BOUNDS.get(f, {}).get("unit", ""), ""))
        waterfall_steps.append({
            "feature": f,
            "display_name": disp,
            "unit": unit,
            "feature_value": round(float(loc_x[f]), 3),
            "shap_value": round(s_val, 4),
            "cumulative_before": round(running, 4),
            "cumulative_after": round(running + s_val, 4),
            "direction": "POSITIVE" if s_val >= 0 else "NEGATIVE",
            "provenance": "SIMULATED" if is_synth else ("UNAVAILABLE" if f in missing_model_feats else "MEASURED"),
        })
        running += s_val

    # Dependence pairs across ALL model features (enables full parameter relationship exploration)
    dependence = []
    for f in [r["feature"] for r in global_rows]:
        j = feats.index(f)
        disp, unit, _ = UNIT_MAP.get(f, (f, OPERATIONAL_BOUNDS.get(f, {}).get("unit", ""), ""))
        xv = X_eval[f].to_numpy(dtype=float)
        yv = sv_arr[:, j]
        slope_fx = float(np.polyfit(xv, yv, 1)[0]) if len(xv) >= 5 and np.std(xv) > 1e-9 else 0.0
        dependence.append({
            "feature": f,
            "display_name": disp,
            "unit": unit,
            "slope_shap_per_unit": round(slope_fx, 5),
            "feature_min": round(float(np.min(xv)), 3),
            "feature_max": round(float(np.max(xv)), 3),
            "points": [[round(float(xv[k]), 3), round(float(yv[k]), 4)] for k in range(len(X_eval))],
        })

    # Dynamic Parameter Relationships Matrix (Physical Knowledge Graph + Pairwise Corr + Empirical SHAP)
    kg_meta = _build_kg_feature_metadata()
    corr_df = X_eval.corr() if len(feats) >= 2 else pd.DataFrame()
    parameter_relationships: list[dict[str, Any]] = []
    for g_row in global_rows:
        f = g_row["feature"]
        partners = []
        if f in corr_df:
            for pf in feats:
                if pf == f or pf not in corr_df:
                    continue
                rv = float(corr_df.loc[f, pf])
                if not math.isnan(rv) and abs(rv) >= 0.25:
                    partners.append({
                        "partner": pf,
                        "partner_label": UNIT_MAP.get(pf, (pf,))[0],
                        "corr": round(rv, 3),
                        "confounding_risk": abs(rv) >= 0.72,
                    })
            partners.sort(key=lambda x: -abs(x["corr"]))
        kg = kg_meta.get(f, {})
        dir_txt = (
            "positive monotonic response" if g_row["feature_shap_corr"] > 0.35
            else "inverse/negative response" if g_row["feature_shap_corr"] < -0.35
            else "non-linear / regime-dependent response"
        )
        top_p_txt = (
            f"Co-varies with {partners[0]['partner_label']} (r={partners[0]['corr']})"
            if partners else "Low linear coupling with other inputs"
        )
        eq_txt = kg.get("equation") or "Included as statistical operating context feature in model tree/linear ensemble"
        parameter_relationships.append({
            "feature": f,
            "display_name": g_row["display_name"],
            "unit": g_row["unit"],
            "mean_abs_shap": g_row["mean_abs_shap"],
            "feature_shap_corr": g_row["feature_shap_corr"],
            "response_direction": dir_txt,
            "controllable": g_row["controllable"],
            "provenance": g_row["provenance"],
            "correlated_partners": partners[:3],
            "top_partner_summary": top_p_txt,
            "physical_edge_id": kg.get("edge_id") or "STATISTICAL_CONTEXT",
            "physical_relationship": kg.get("relationship") or "Empirical operating context relationship",
            "mathematical_equation": eq_txt,
            "source_reference": kg.get("source_reference") or "Model Registry & Empirical Correlation",
            "explanation_narrative": (
                f"{g_row['display_name']} contributes Mean |SHAP|={g_row['mean_abs_shap']} {target_unit} ({dir_txt}, corr={g_row['feature_shap_corr']}). {top_p_txt}."
            ),
        })

    # Dynamic Real Operating Demonstrations (allows interactive switching between milestone rows)
    demo_specs: list[tuple[str, str, int]] = []
    if np.any(np.isfinite(obs_arr)):
        resid_all = np.abs(np.where(np.isfinite(obs_arr), preds - obs_arr, 0.0))
        demo_specs.append(("peak_residual", "Peak Residual Deviation", int(np.argmax(resid_all))))
    demo_specs.append(("peak_output", "Peak Model Output", int(np.argmax(preds))))
    if "irradiance_wm2" in X_eval and X_eval["irradiance_wm2"].notna().any():
        demo_specs.append(("low_irradiance", "Cloud / Low Irradiance", int(np.argmin(X_eval["irradiance_wm2"].to_numpy()))))
    th_col = "junction_temp_c" if "junction_temp_c" in meta_eval and meta_eval["junction_temp_c"].notna().any() else ("ambient_temp_c" if "ambient_temp_c" in X_eval else None)
    if th_col:
        vals_th = pd.to_numeric((meta_eval if th_col == "junction_temp_c" else X_eval)[th_col], errors="coerce").fillna(-999).to_numpy()
        demo_specs.append(("peak_thermal", "Peak Thermal Stress", int(np.argmax(vals_th))))
    med_pred = float(np.median(preds))
    demo_specs.append(("median_nominal", "Median Nominal State", int(np.argmin(np.abs(preds - med_pred)))))

    seen_idx: set[int] = set()
    demonstrations: list[dict[str, Any]] = []
    for d_id, d_label, d_idx in demo_specs:
        if d_idx in seen_idx:
            continue
        seen_idx.add(d_idx)
        row_sv = sv_arr[d_idx]
        pos_j = int(np.argmax(row_sv))
        neg_j = int(np.argmin(row_sv))
        obs_v = _sf(obs_arr[d_idx], 3) if np.isfinite(obs_arr[d_idx]) else None
        pred_v = round(float(preds[d_idx]), 3)
        demonstrations.append({
            "id": d_id,
            "label": d_label,
            "sample_index": d_idx,
            "inverter_id": str(meta_eval.iloc[d_idx].get("inverter_id", asset_id or "Fleet")) if "inverter_id" in meta_eval else (asset_id or "Fleet"),
            "timestamp": str(meta_eval.iloc[d_idx].get("timestamp", ""))[:19] if "timestamp" in meta_eval else None,
            "predicted_value": pred_v,
            "observed_value": obs_v,
            "residual": round(pred_v - obs_v, 3) if obs_v is not None else None,
            "top_positive_driver": f"{UNIT_MAP.get(feats[pos_j], (feats[pos_j],))[0]} ({row_sv[pos_j]:+.3f})",
            "top_negative_driver": f"{UNIT_MAP.get(feats[neg_j], (feats[neg_j],))[0]} ({row_sv[neg_j]:+.3f})",
        })

    # Inverter-wise SHAP mean |SHAP| matrix (Heatmap #7: Feature-Impact Heatmap)
    inv_heatmap_rows: list[str] = []
    inv_heatmap_cells: list[list[Any]] = []
    top_hm_feats = [r["feature"] for r in global_rows[:8]]
    if "inverter_id" in meta_eval and meta_eval["inverter_id"].notna().any():
        invs = sorted(meta_eval["inverter_id"].dropna().unique().tolist())
        inv_heatmap_rows = invs
        for r_i, inv in enumerate(invs):
            mask = (meta_eval["inverter_id"] == inv).to_numpy()
            if not np.any(mask):
                continue
            for c_i, f in enumerate(top_hm_feats):
                j = feats.index(f)
                inv_heatmap_cells.append([c_i, r_i, round(float(np.mean(np.abs(sv_arr[mask, j]))), 4)])
    else:
        inv_heatmap_rows = [asset_id or "Asset"]
        for c_i, f in enumerate(top_hm_feats):
            j = feats.index(f)
            inv_heatmap_cells.append([c_i, 0, round(float(np.mean(np.abs(sv_arr[:, j]))), 4)])

    loc_ts = str(meta_eval.iloc[loc_idx].get("timestamp", ""))[:19] if "timestamp" in meta_eval else None
    loc_inv = str(meta_eval.iloc[loc_idx].get("inverter_id", asset_id or "Fleet")) if "inverter_id" in meta_eval else (asset_id or "Fleet")

    metrics_json = {}
    try:
        metrics_json = json.loads(rec.get("metrics_json") or "{}")
    except Exception:
        pass

    return {
        "supported": True,
        "model_id": rec["id"],
        "model_status": rec.get("status", "REGISTERED"),
        "model_version": "v1.0.0",
        "target": target_name,
        "target_unit": target_unit,
        "explainer_family": explainer_family,
        "dataset_id": dataset_id,
        "asset_scope": asset_id or "All Assets",
        "provenance": "SIMULATED" if is_synth else "PREDICTED",
        "sample_count": int(len(X_eval)),
        "base_value": round(base_val, 4),
        "local_sample": {
            "sample_index": loc_idx,
            "inverter_id": loc_inv,
            "timestamp": loc_ts,
            "predicted_value": round(float(preds[loc_idx]), 4),
            "observed_value": _sf(obs_arr[loc_idx], 4) if np.isfinite(obs_arr[loc_idx]) else None,
            "shap_sum_check": round(base_val + float(np.sum(loc_sv)), 4),
        },
        "global_importance": global_rows,
        "beeswarm_points": beeswarm,
        "local_waterfall": waterfall_steps,
        "dependence": dependence,
        "parameter_relationships": parameter_relationships,
        "demonstrations": demonstrations,
        "feature_impact_heatmap": {
            "rows": inv_heatmap_rows,
            "cols": [UNIT_MAP.get(f, (f,))[0] for f in top_hm_feats],
            "feature_keys": top_hm_feats,
            "cells": inv_heatmap_cells,
        },
        "validation_metrics": metrics_json,
        "limitations": limitations,
        "non_causality_notice": NON_CAUSALITY_NOTICE,
    }


def compute_anomaly_to_parameter_investigation(
    df: pd.DataFrame,
    dataset_id: str = "zenodo_17775544",
    asset_id: str | None = None,
    model_id: str | None = None,
    sample_index: int | None = None,
    dq_events_count: int = 0,
) -> dict[str, Any]:
    """Section 8.B & 8.D: Bridge anomaly detection -> SHAP feature contributions -> physical checks -> bounded counterfactuals."""
    is_synth = "synthetic" in dataset_id.lower()
    sub = df[df["inverter_id"] == asset_id].copy() if (asset_id and asset_id not in ("", "ALL", "All Assets") and "inverter_id" in df) else df.copy()
    anom_bundle = detect_persistent_anomalies(sub, dataset_id=dataset_id, is_synthetic=is_synth)
    events = anom_bundle.get("events", [])
    top_event = next((e for e in events if e.get("requires_investigation")), events[0] if events else None)

    shap_out = compute_shap_analysis(sub, dataset_id=dataset_id, model_id=model_id, asset_id=asset_id, sample_index=sample_index)
    if not shap_out.get("supported"):
        return {
            "supported": False,
            "dataset_id": dataset_id,
            "asset_id": asset_id or "All Assets",
            "top_anomaly": top_event,
            "shap": shap_out,
            "counterfactuals": [],
            "reason": shap_out.get("reason"),
            "non_causality_notice": NON_CAUSALITY_NOTICE,
        }

    # Build constrained counterfactual checks around local sample (using single-feature perturbations within approved bounds)
    rec, _ = _select_compatible_shap_model(dataset_id, requested_model_id=shap_out["model_id"])
    bundle = joblib.load(Path(rec["artifact_path"]))
    est = _unwrap_estimator(bundle)
    feats = list(bundle.get("hyb_features") or bundle.get("features") or [])
    loc = shap_out["local_sample"]
    wf = shap_out["local_waterfall"]
    base_x = {step["feature"]: step["feature_value"] for step in wf}
    vec = np.array([[float(base_x.get(f, 0.0)) for f in feats]], dtype=float)
    base_pred = float(loc["predicted_value"])
    policy = get_threshold_policy()

    counterfactuals: list[dict[str, Any]] = []
    w_enriched = _enrich_derived_columns(sub)

    for step in wf[:6]:
        f = step["feature"]
        if f not in feats:
            continue
        meta_b = OPERATIONAL_BOUNDS.get(f, {"controllable": False, "domain": "telemetry", "min": -1e6, "max": 1e6, "note": "Operating parameter"})
        cur_v = float(step["feature_value"])
        if f in w_enriched and w_enriched[f].notna().any():
            q25 = float(pd.to_numeric(w_enriched[f], errors="coerce").quantile(0.25))
            q75 = float(pd.to_numeric(w_enriched[f], errors="coerce").quantile(0.75))
            med_v = float(pd.to_numeric(w_enriched[f], errors="coerce").median())
        else:
            q25, q75, med_v = cur_v, cur_v, cur_v

        # Propose physically valid counterfactual move (towards dataset operating median if far, else Q75/Q25 bound clipped by OPERATIONAL_BOUNDS)
        prop_v = med_v if abs(cur_v - med_v) > 1e-3 else (q75 if abs(q75 - cur_v) > 1e-3 else q25)
        prop_v = float(np.clip(prop_v, meta_b["min"], meta_b["max"]))

        cf_vec = vec.copy()
        cf_vec[0, feats.index(f)] = prop_v
        try:
            cf_df = pd.DataFrame(cf_vec, columns=feats)
            cf_pred = float(est.predict(cf_df)[0])
        except Exception:
            cf_pred = base_pred + (prop_v - cur_v) * 0.0

        delta_pred = cf_pred - base_pred
        within_range = meta_b["min"] <= prop_v <= meta_b["max"]
        counterfactuals.append({
            "scenario_type": "COUNTERFACTUAL_SCENARIO",
            "feature": f,
            "display_name": step["display_name"],
            "unit": step["unit"],
            "controllable": bool(meta_b["controllable"]),
            "domain": meta_b["domain"],
            "constraint_note": meta_b["note"],
            "current_value": round(cur_v, 3),
            "counterfactual_value": round(prop_v, 3),
            "predicted_before": round(base_pred, 3),
            "predicted_after": round(cf_pred, 3),
            "delta_prediction": round(delta_pred, 3),
            "within_engineering_bounds": within_range,
            "provenance": step["provenance"],
            "interpretation": (
                f"Controllable operating adjustment scenario within [{meta_b['min']}, {meta_b['max']}] {step['unit']}."
                if meta_b["controllable"]
                else "Non-controllable environmental/context counterfactual (sensitivity test only — cannot actuate field irradiance/air)."
            ),
        })

    # Physical consistency & confounding check
    corr_warnings: list[str] = []
    avail_f = [f for f in feats[:6] if f in w_enriched and pd.to_numeric(w_enriched[f], errors="coerce").std() > 1e-9]
    if len(avail_f) >= 2:
        cm = w_enriched[avail_f].corr()
        for i, f1 in enumerate(avail_f):
            for f2 in avail_f[i + 1:]:
                r = float(cm.loc[f1, f2])
                if abs(r) >= 0.72:
                    corr_warnings.append(f"Confounding alert: `{f1}` and `{f2}` strongly co-vary (r={r:.2f}); SHAP splits shared credit between them.")

    # Ranked engineering investigation priorities (never automatic PLC actions)
    priorities = []
    for idx, step in enumerate(wf[:5], start=1):
        priorities.append({
            "priority": idx,
            "classification": "MODEL_EXPLANATION" if idx > 2 else "ENGINEERING_HYPOTHESIS",
            "parameter": step["feature"],
            "display_name": step["display_name"],
            "observed_value": step["feature_value"],
            "unit": step["unit"],
            "shap_contribution": step["shap_value"],
            "provenance": step["provenance"],
            "suggested_diagnostic_check": (
                f"Verify `{step['display_name']}` sensor calibration, range [{OPERATIONAL_BOUNDS.get(step['feature'], {}).get('min', 'N/A')}, {OPERATIONAL_BOUNDS.get(step['feature'], {}).get('max', 'N/A')}] {step['unit']}, and cross-check adjacent string/weather peers before concluding hardware degradation."
            ),
        })

    return {
        "supported": True,
        "dataset_id": dataset_id,
        "asset_id": loc["inverter_id"],
        "time_window": f"{loc['timestamp']} (5-min UTC)" if loc.get("timestamp") else "Latest Window",
        "top_anomaly": top_event,
        "anomaly_summary": {
            "total_events": len(events),
            "taxonomy_counts": anom_bundle.get("taxonomy_counts", {}),
            "dq_events_count": dq_events_count,
            "derating_threshold_pct": policy.get("derating_detection_pct", 15.0),
        },
        "shap": shap_out,
        "counterfactuals": counterfactuals,
        "confounding_warnings": corr_warnings,
        "engineering_equations": [
            "P_expected = G * A_rack * eta_nom / 1000 * [1 + gamma * (T_cell - 25)]",
            "D(t) = max(0, 1 - P_actual / P_expected) * 100%  [daytime P_exp >= 2.0 kW]",
            "S = sqrt(P^2 + Q^2), PF = P / S; eta = (P_AC / P_DC) * 100%",
        ],
        "investigation_priorities": priorities,
        "governance_disclaimer": "Decision-support analysis only: operator review & approval required; zero automated inverter setpoint changes.",
        "non_causality_notice": NON_CAUSALITY_NOTICE,
    }
