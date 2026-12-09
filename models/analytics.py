"""Analytical, hybrid ML, anomaly/fault diagnosis, and CPDU engines."""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    IsolationForest,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)


THERMAL_FEATURES = [
    "irradiance_wm2",
    "ambient_temp_c",
    "heatsink_temp_c",
    "ac_power_kw",
    "pv_power_kw",
    "dc_power_kw",
    "dc_voltage_v",
    "dc_current_a",
    "estimated_losses_kw",
    "efficiency_pct",
    "relative_humidity_pct",
    "wind_speed_ms",
    "power_factor",
    "grid_frequency_hz",
    "power_ramp_kw",
    "hour_utc",
]


def normalize_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize Zenodo, synthetic fallback, or user-uploaded telemetry schemas."""
    d = df.copy()
    if "timestamp" not in d:
        for col in ["date", "datetime", "time", "Date", "Timestamp"]:
            if col in d:
                d = d.rename(columns={col: "timestamp"})
                break
    if "timestamp" in d:
        d["timestamp"] = pd.to_datetime(d["timestamp"], errors="coerce", utc=True)

    if "inverter_id" not in d:
        wide = [
            c
            for c in d.columns
            if c.lower().startswith("inverter") and pd.api.types.is_numeric_dtype(d[c])
        ]
        if wide:
            idcol = "timestamp" if "timestamp" in d else None
            d = d.melt(
                id_vars=[idcol] if idcol else [],
                value_vars=wide,
                var_name="inverter_id",
                value_name="pv_power_w",
            )
            d["inverter_id"] = (
                d["inverter_id"].str.upper().str.replace("INVERTER", "INV-", regex=False)
            )
    if "inverter_id" not in d:
        d["inverter_id"] = d["device_id"].astype(str) if "device_id" in d else "INV-01"
    d["inverter_id"] = d["inverter_id"].astype(str)

    aliases = {
        "pv_power_kw": ["pv_power_kw", "pv_power_w"],
        "junction_temp_c": ["junction_temp_c", "junction_temp_c_est_synthetic", "tj_c"],
        "heatsink_temp_c": ["heatsink_temp_c", "heatsink_temp_c_est_synthetic"],
        "ambient_temp_c": ["ambient_temp_c", "temperature_2m", "air_temp"],
        "irradiance_wm2": [
            "irradiance_wm2",
            "shortwave_radiation",
            "global_tilted_irradiance",
            "ghi",
            "gti",
        ],
        "ac_power_kw": ["ac_power_kw", "ac_power_w", "ac_power_kw_est"],
        "dc_power_kw": ["dc_power_kw", "dc_power_kw_est"],
        "dc_voltage_v": ["dc_voltage_v", "dc_voltage_v_synthetic"],
        "dc_current_a": ["dc_current_a", "dc_current_a_synthetic"],
        "estimated_losses_kw": ["estimated_losses_kw", "estimated_losses_kw_synthetic"],
        "scenario_label": ["scenario_label", "fault_label_synthetic"],
    }
    for dst, opts in aliases.items():
        src = next((c for c in opts if c in d.columns), None)
        if src and src != dst:
            if src in ("pv_power_w", "ac_power_w"):
                d[dst] = pd.to_numeric(d[src], errors="coerce") / 1000.0
            elif dst == "scenario_label":
                d[dst] = d[src].astype(str)
            else:
                d[dst] = pd.to_numeric(d[src], errors="coerce")

    if "wind_speed_ms" not in d and "wind_speed_kmh" in d:
        d["wind_speed_ms"] = pd.to_numeric(d["wind_speed_kmh"], errors="coerce") / 3.6

    numeric_cols = [
        "junction_temp_c",
        "heatsink_temp_c",
        "ambient_temp_c",
        "irradiance_wm2",
        "ac_power_kw",
        "pv_power_kw",
        "dc_power_kw",
        "dc_voltage_v",
        "dc_current_a",
        "efficiency_pct",
        "power_factor",
        "grid_frequency_hz",
        "relative_humidity_pct",
        "wind_speed_ms",
        "estimated_losses_kw",
        "power_ramp_kw",
    ]
    for col in numeric_cols:
        if col in d:
            d[col] = pd.to_numeric(d[col], errors="coerce")

    if "timestamp" in d and d["timestamp"].notna().any() and "hour_utc" not in d:
        d["hour_utc"] = d["timestamp"].dt.hour

    if "ac_power_kw" in d and "dc_power_kw" in d and "efficiency_pct" not in d:
        d["efficiency_pct"] = np.where(
            d["dc_power_kw"] > 0.2, 100.0 * d["ac_power_kw"] / d["dc_power_kw"], 0.0
        )

    if "timestamp" in d and d["timestamp"].notna().any():
        d = d.sort_values(["timestamp", "inverter_id"]).reset_index(drop=True)
    return d


def compute_physics_baseline(df: pd.DataFrame) -> pd.Series:
    """Compact reduced-order electrothermal Tj baseline (uncalibrated demo parameters)."""
    if "estimated_losses_kw" in df and df["estimated_losses_kw"].notna().any():
        p_loss = df["estimated_losses_kw"].fillna(0.0).clip(lower=0.0)
    elif {"dc_power_kw", "ac_power_kw"}.issubset(df.columns):
        p_loss = (df["dc_power_kw"].fillna(0.0) - df["ac_power_kw"].fillna(0.0)).clip(lower=0.0)
    elif "ac_power_kw" in df:
        p_loss = (df["ac_power_kw"].fillna(0.0) * 0.035).clip(lower=0.0)
    elif "pv_power_kw" in df:
        p_loss = (df["pv_power_kw"].fillna(0.0) * 0.035).clip(lower=0.0)
    else:
        p_loss = pd.Series(0.0, index=df.index)

    if "heatsink_temp_c" in df and df["heatsink_temp_c"].notna().any():
        return (df["heatsink_temp_c"].ffill().bfill().fillna(25.0) + 1.5 + 3.2 * p_loss).astype(float)

    amb = (
        df["ambient_temp_c"].fillna(25.0)
        if "ambient_temp_c" in df
        else pd.Series(25.0, index=df.index)
    )
    irr = (
        df["irradiance_wm2"].fillna(0.0)
        if "irradiance_wm2" in df
        else pd.Series(0.0, index=df.index)
    )
    return (amb + 0.015 * irr + 5.5 * p_loss).astype(float)


def _regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    return {
        "MAE (°C)": float(mean_absolute_error(y_true, y_pred)),
        "RMSE (°C)": float(mean_squared_error(y_true, y_pred) ** 0.5),
        "R²": float(r2_score(y_true, y_pred)) if len(np.unique(y_true)) > 1 else float("nan"),
        "Max Error (°C)": float(np.max(np.abs(y_true - y_pred))),
    }


def run_thermal_models(df: pd.DataFrame) -> dict[str, Any]:
    """Train & evaluate Physics, RF, HistGB, GB, and Hybrid Residual models on chronological split."""
    d = df.copy()
    d["tj_physics_c"] = compute_physics_baseline(d)

    target = next((c for c in ["junction_temp_c", "junction_temp_c_est_synthetic"] if c in d), None)
    features = [c for c in THERMAL_FEATURES if c in d and pd.api.types.is_numeric_dtype(d[c])]
    if not target or not features or len(d.dropna(subset=[target])) < 60:
        return {"df": d, "available": False, "features": features, "target": target}

    valid_mask = d[target].notna()
    z = d.loc[valid_mask].copy()
    if "timestamp" in z and z["timestamp"].notna().any():
        z = z.sort_values("timestamp")

    X = z[features].replace([np.inf, -np.inf], np.nan)
    medians = X.median(numeric_only=True).fillna(0.0)
    X = X.fillna(medians).fillna(0.0)
    y = z[target].astype(float)
    y_phys = z["tj_physics_c"].astype(float)

    split = max(30, min(len(z) - 10, int(len(z) * 0.8)))
    X_tr, X_te = X.iloc[:split], X.iloc[split:]
    y_tr, y_te = y.iloc[:split], y.iloc[split:]
    phys_tr, phys_te = y_phys.iloc[:split], y_phys.iloc[split:]

    rf = RandomForestRegressor(
        n_estimators=120, min_samples_leaf=2, max_features=0.9, n_jobs=-1, random_state=42
    )
    hgb = HistGradientBoostingRegressor(max_iter=160, learning_rate=0.07, random_state=42)
    gbr = GradientBoostingRegressor(n_estimators=110, learning_rate=0.07, max_depth=4, random_state=42)

    # Hybrid residual learner predicts (Tj - Tj_physics) using features + Tj_physics
    X_tr_hyb = X_tr.assign(tj_physics_c=phys_tr.values)
    X_te_hyb = X_te.assign(tj_physics_c=phys_te.values)
    res_tr = y_tr - phys_tr
    hybrid_res = HistGradientBoostingRegressor(max_iter=160, learning_rate=0.07, random_state=42)

    rf.fit(X_tr, y_tr)
    hgb.fit(X_tr, y_tr)
    gbr.fit(X_tr, y_tr)
    hybrid_res.fit(X_tr_hyb, res_tr)

    pred_rf_te = rf.predict(X_te)
    pred_hgb_te = hgb.predict(X_te)
    pred_gbr_te = gbr.predict(X_te)
    pred_hyb_te = phys_te.values + hybrid_res.predict(X_te_hyb)

    benchmarks = pd.DataFrame(
        [
            {"Model": "Physics RC Baseline (Uncalibrated)", **_regression_metrics(y_te.values, phys_te.values)},
            {"Model": "Random Forest", **_regression_metrics(y_te.values, pred_rf_te)},
            {"Model": "HistGradientBoosting", **_regression_metrics(y_te.values, pred_hgb_te)},
            {"Model": "Gradient Boosting", **_regression_metrics(y_te.values, pred_gbr_te)},
            {"Model": "Hybrid (Physics + ML Residual)", **_regression_metrics(y_te.values, pred_hyb_te)},
        ]
    )

    # Leave-One-Inverter-Out cross-machine transfer test (if >= 2 machines)
    loio_rows = []
    if z["inverter_id"].nunique() >= 2:
        for inv_id in sorted(z["inverter_id"].unique()):
            mask = z["inverter_id"] == inv_id
            if mask.sum() < 10 or (~mask).sum() < 30:
                continue
            rf_cv = RandomForestRegressor(n_estimators=60, min_samples_leaf=2, n_jobs=-1, random_state=42)
            hyb_cv = HistGradientBoostingRegressor(max_iter=100, learning_rate=0.07, random_state=42)
            rf_cv.fit(X.loc[~mask], y.loc[~mask])
            hyb_cv.fit(X.loc[~mask].assign(tj_physics_c=y_phys.loc[~mask].values), y.loc[~mask] - y_phys.loc[~mask])
            p_rf = rf_cv.predict(X.loc[mask])
            p_hyb = y_phys.loc[mask].values + hyb_cv.predict(X.loc[mask].assign(tj_physics_c=y_phys.loc[mask].values))
            loio_rows.append(
                {
                    "Held-out Machine": inv_id,
                    "Samples": int(mask.sum()),
                    "RF MAE (°C)": float(mean_absolute_error(y.loc[mask], p_rf)),
                    "Hybrid MAE (°C)": float(mean_absolute_error(y.loc[mask], p_hyb)),
                    "Physics MAE (°C)": float(mean_absolute_error(y.loc[mask], y_phys.loc[mask])),
                }
            )
    loio_df = pd.DataFrame(loio_rows)

    # Refit on full available data for fleet inference & disagreement quantification
    rf_full = RandomForestRegressor(
        n_estimators=120, min_samples_leaf=2, max_features=0.9, n_jobs=-1, random_state=42
    ).fit(X, y)
    hgb_full = HistGradientBoostingRegressor(max_iter=160, learning_rate=0.07, random_state=42).fit(X, y)
    hyb_full = HistGradientBoostingRegressor(max_iter=160, learning_rate=0.07, random_state=42).fit(
        X.assign(tj_physics_c=y_phys.values), y - y_phys
    )

    allX = d.reindex(columns=features).replace([np.inf, -np.inf], np.nan).fillna(medians).fillna(0.0)
    allX_hyb = allX.assign(tj_physics_c=d["tj_physics_c"].values)

    d["predicted_junction_temp_c"] = rf_full.predict(allX)
    d["pred_hgb_tj_c"] = hgb_full.predict(allX)
    d["pred_hybrid_tj_c"] = d["tj_physics_c"] + hyb_full.predict(allX_hyb)
    d["hybrid_residual_c"] = d["pred_hybrid_tj_c"] - d["tj_physics_c"]
    d["model_disagreement_c"] = np.abs(d["predicted_junction_temp_c"] - d["pred_hgb_tj_c"])
    d["physics_ml_gap_c"] = np.abs(d["predicted_junction_temp_c"] - d["tj_physics_c"])
    d["is_holdout"] = False
    d.loc[z.index[split:], "is_holdout"] = True

    importance_df = pd.DataFrame(
        {"Feature": features, "Importance": rf_full.feature_importances_}
    ).sort_values("Importance", ascending=False)

    holdout_df = pd.DataFrame(
        {
            "timestamp": z["timestamp"].iloc[split:] if "timestamp" in z else z.index[split:],
            "inverter_id": z["inverter_id"].iloc[split:],
            "Actual Tj (°C)": y_te.values,
            "Physics Baseline (°C)": phys_te.values,
            "Random Forest (°C)": pred_rf_te,
            "HistGradientBoosting (°C)": pred_hgb_te,
            "Hybrid Residual (°C)": pred_hyb_te,
        }
    )

    return {
        "df": d,
        "available": True,
        "target": target,
        "features": features,
        "benchmarks": benchmarks,
        "loio": loio_df,
        "importance": importance_df,
        "holdout_df": holdout_df,
        "split_info": {"train_rows": int(split), "test_rows": int(len(z) - split)},
    }


def run_anomaly_and_fault_models(df: pd.DataFrame, features: list[str]) -> dict[str, Any]:
    """Run IsolationForest anomaly scoring and RandomForest fault classification if labels exist."""
    d = df.copy()
    used = [c for c in features if c in d and pd.api.types.is_numeric_dtype(d[c])]
    if not used or len(d) < 60:
        return {"df": d, "anomaly_available": False, "classifier_available": False}

    X = d[used].replace([np.inf, -np.inf], np.nan)
    X = X.fillna(X.median(numeric_only=True)).fillna(0.0)

    # Fit IsolationForest on NORMAL rows if labelled, else on full data
    if "scenario_label" in d and (d["scenario_label"] == "NORMAL").sum() >= 50:
        normal_idx = d["scenario_label"] == "NORMAL"
        iso = IsolationForest(n_estimators=120, contamination=0.04, random_state=42, n_jobs=-1)
        iso.fit(X.loc[normal_idx])
    else:
        iso = IsolationForest(n_estimators=120, contamination=0.05, random_state=42, n_jobs=-1)
        iso.fit(X)

    # Higher anomaly_severity means more anomalous (invert decision_function)
    raw_score = iso.decision_function(X)
    d["anomaly_score"] = np.clip((0.15 - raw_score) / 0.35, 0.0, 1.0)
    d["anomaly_flag"] = iso.predict(X) == -1

    clf_metrics: dict[str, Any] = {}
    cm_df = pd.DataFrame()
    classifier_available = False

    if "scenario_label" in d and d["scenario_label"].nunique() >= 2:
        counts = d["scenario_label"].value_counts()
        valid_classes = counts[counts >= 10].index.tolist()
        if len(valid_classes) >= 2:
            sub = d[d["scenario_label"].isin(valid_classes)].copy()
            if "timestamp" in sub and sub["timestamp"].notna().any():
                sub = sub.sort_values("timestamp")
            Xc = X.loc[sub.index]
            yc = sub["scenario_label"].astype(str)
            split = max(30, min(len(sub) - 10, int(len(sub) * 0.8)))
            if yc.iloc[:split].nunique() >= 2 and yc.iloc[split:].nunique() >= 1:
                clf = RandomForestClassifier(
                    n_estimators=120, class_weight="balanced", n_jobs=-1, random_state=42
                )
                clf.fit(Xc.iloc[:split], yc.iloc[:split])
                y_pred = clf.predict(Xc.iloc[split:])
                labels = sorted(yc.unique().tolist())
                clf_metrics = {
                    "Accuracy": float(accuracy_score(yc.iloc[split:], y_pred)),
                    "Macro F1": float(f1_score(yc.iloc[split:], y_pred, average="macro", zero_division=0)),
                    "Holdout Rows": int(len(sub) - split),
                }
                cm = confusion_matrix(yc.iloc[split:], y_pred, labels=labels)
                cm_df = pd.DataFrame(cm, index=labels, columns=labels)

                clf_full = RandomForestClassifier(
                    n_estimators=120, class_weight="balanced", n_jobs=-1, random_state=42
                ).fit(Xc, yc)
                probs = clf_full.predict_proba(X)
                d["predicted_fault_class"] = clf_full.classes_[np.argmax(probs, axis=1)]
                d["fault_confidence"] = np.max(probs, axis=1)
                classifier_available = True

    return {
        "df": d,
        "anomaly_available": True,
        "classifier_available": classifier_available,
        "clf_metrics": clf_metrics,
        "confusion_matrix": cm_df,
    }


def run_cpdu_engine(
    df: pd.DataFrame,
    window: int = 12,
    z_threshold: float = 2.5,
    p_min: float = 0.5,
    q_min: float = 0.7,
) -> pd.DataFrame:
    """Apply the 6-stage Context-Normalised Persistent Degradation Update (CPDU) per inverter."""
    d = df.copy()
    target = next((c for c in ["junction_temp_c", "junction_temp_c_est_synthetic"] if c in d), None)
    pred_col = "pred_hybrid_tj_c" if "pred_hybrid_tj_c" in d else "predicted_junction_temp_c"
    if not target or pred_col not in d:
        return d

    d["cpdu_residual_c"] = d[target] - d[pred_col]

    # Rolling sensor missingness across core telemetry fields
    check_cols = [
        c
        for c in ["irradiance_wm2", "ambient_temp_c", "heatsink_temp_c", "ac_power_kw", "pv_power_kw", target]
        if c in d
    ]
    missing_frac = d[check_cols].isna().mean(axis=1) if check_cols else pd.Series(0.0, index=d.index)

    # Physical plausibility violations
    implausible = pd.Series(0.0, index=d.index)
    if "ambient_temp_c" in d:
        implausible += ((d[target] < d["ambient_temp_c"] - 8.0) | (d[target] > 175.0)).fillna(False).astype(float) * 0.45
    if {"ac_power_kw", "dc_power_kw"}.issubset(d.columns):
        implausible += ((d["ac_power_kw"] > d["dc_power_kw"] + 1.0) & (d["dc_power_kw"] > 0.5)).fillna(False).astype(float) * 0.35

    results = []
    for _, grp in d.groupby("inverter_id", sort=False):
        g = grp.sort_values("timestamp").copy() if "timestamp" in grp else grp.copy()

        # Stage 3: Context-normalised deviation z_t using rolling sigma_t (with 0.6 C floor)
        rolling_sigma = g["cpdu_residual_c"].rolling(max(window * 2, 12), min_periods=4).std().fillna(0.8)
        sigma_t = np.maximum(rolling_sigma.values, 0.6)
        g["cpdu_z_score"] = g["cpdu_residual_c"].values / (sigma_t + 1e-6)

        # Stage 4: Persistence score P_t over observation window W
        exceed = (np.abs(g["cpdu_z_score"]) > z_threshold).astype(float)
        g["cpdu_persistence_p"] = exceed.rolling(window, min_periods=1).mean()

        # Stage 5: Measurement quality score Q_t in [0, 1]
        stuck_penalty = pd.Series(0.0, index=g.index)
        if "heatsink_temp_c" in g:
            pwr = g["ac_power_kw"].fillna(0.0) if "ac_power_kw" in g else g.get("pv_power_kw", pd.Series(0.0, index=g.index)).fillna(0.0)
            hs_std = g["heatsink_temp_c"].rolling(6, min_periods=4).std().fillna(1.0)
            stuck_penalty = ((hs_std < 1e-4) & (pwr > 2.0)).astype(float) * 0.45

        q_raw = 1.0 - missing_frac.loc[g.index].values - implausible.loc[g.index].values - stuck_penalty.values
        g["cpdu_quality_q"] = np.clip(q_raw, 0.0, 1.0)

        # Stage 6: Evidence Gate G_t
        g["cpdu_gate_open"] = (g["cpdu_persistence_p"] >= p_min) & (g["cpdu_quality_q"] >= q_min)

        g["cpdu_state"] = np.select(
            [
                g["cpdu_gate_open"],
                (g["cpdu_persistence_p"] >= p_min) & (g["cpdu_quality_q"] < q_min),
                g["cpdu_quality_q"] < q_min,
                g["cpdu_persistence_p"] > 0.0,
            ],
            [
                "CONFIRMED_PERSISTENT_DEVIATION",
                "ABSTAIN_LOW_SENSOR_QUALITY",
                "SENSOR_QUALITY_WARNING",
                "TRANSIENT_DEVIATION",
            ],
            default="NOMINAL",
        )

        # Illustrative thermal stress increment (proxy only, not calibrated Coffin-Manson RUL)
        tj_swing = g[target].diff().abs().fillna(0.0)
        stress_inc = 0.002 * np.maximum(tj_swing - 1.0, 0.0) + 0.005 * np.maximum(np.abs(g["cpdu_residual_c"]) - 1.5, 0.0)
        g["ungated_damage_proxy"] = stress_inc.cumsum()
        g["cpdu_gated_damage_proxy"] = (stress_inc * g["cpdu_gate_open"].astype(float)).cumsum()
        results.append(g)

    out = pd.concat(results, axis=0)
    return out.sort_values(["timestamp", "inverter_id"]).reset_index(drop=True) if "timestamp" in out else out


def simulate_transformer_cpdu(
    load_ratio_k: float = 0.85,
    ambient_c: float = 32.0,
    cooling_efficiency: float = 1.0,
    inject_fault_hours: int = 18,
    inject_sensor_drift: bool = False,
) -> pd.DataFrame:
    """Interactive IEC-style transformer hotspot + CPDU sandbox (demonstration simulation)."""
    rng = np.random.default_rng(7)
    hours = np.arange(0, 96)
    diurnal = np.sin((hours - 8) * np.pi / 12)
    amb = ambient_c + 4.5 * diurnal + rng.normal(0, 0.4, len(hours))
    k_profile = np.clip(load_ratio_k + 0.18 * diurnal + rng.normal(0, 0.03, len(hours)), 0.25, 1.45)

    # Simplified IEC 60076-7 inspired steady-state + 1st-order thermal rise
    delta_top_oil_rated = 45.0 / max(cooling_efficiency, 0.4)
    delta_hs_rated = 23.0
    expected_top_oil = amb + delta_top_oil_rated * (k_profile**1.6)
    expected_hotspot = expected_top_oil + delta_hs_rated * (k_profile**1.6)

    measured_hotspot = expected_hotspot + rng.normal(0, 0.7, len(hours))
    # Transient spike at hour 20..22 (should NOT open CPDU gate)
    measured_hotspot[20:23] += 11.0
    # Persistent cooling degradation fault starting near end
    start = max(30, len(hours) - inject_fault_hours)
    measured_hotspot[start:] += np.linspace(4.0, 14.0, len(hours) - start)
    if inject_sensor_drift:
        measured_hotspot[40:55] += 18.0

    residual = measured_hotspot - expected_hotspot
    z = residual / 1.1
    p = pd.Series((np.abs(z) > 2.5).astype(float)).rolling(6, min_periods=1).mean().values
    q = np.ones(len(hours))
    if inject_sensor_drift:
        q[40:55] = 0.45
    gate = (p >= 0.5) & (q >= 0.7)
    # IEC relative thermal ageing rate V = 2^((Th - 98)/6)
    ageing_rate = 2.0 ** ((measured_hotspot - 98.0) / 6.0)
    return pd.DataFrame(
        {
            "Hour": hours,
            "Load Ratio (K)": k_profile,
            "Expected Hotspot (°C)": expected_hotspot,
            "Measured Hotspot (°C)": measured_hotspot,
            "Persistence (P_t)": p,
            "Quality (Q_t)": q,
            "CPDU Gate": gate,
            "Ungated Ageing Index": np.cumsum(ageing_rate),
            "CPDU-Gated Ageing Index": np.cumsum(ageing_rate * gate.astype(float)),
        }
    )


def simulate_bess_cpdu(
    c_rate: float = 0.6,
    cell_temp_c: float = 30.0,
    capacity_fade_pct: float = 4.5,
    inject_temp_bias: bool = True,
) -> pd.DataFrame:
    """Interactive BESS temperature-aware SOH + CPDU sandbox (demonstration simulation)."""
    rng = np.random.default_rng(11)
    days = np.arange(0, 90)
    temp = cell_temp_c + 6.0 * np.sin(days * 2 * np.pi / 30) + rng.normal(0, 0.6, len(days))
    true_soh = 98.0 - (capacity_fade_pct / 90.0) * days * (0.8 + 0.35 * c_rate)
    # Raw Coulomb counting exhibits temporary temperature bias when cold
    temp_bias = -0.18 * (30.0 - temp) if inject_temp_bias else 0.0
    raw_soh = true_soh + temp_bias + rng.normal(0, 0.35, len(days))
    # Context-normalised expected SOH accounts for cell temperature
    expected_soh = 98.0 - 0.025 * days + temp_bias * 0.9
    residual = raw_soh - expected_soh
    z = np.abs(residual) / 0.75
    p = pd.Series((z > 2.2).astype(float)).rolling(7, min_periods=1).mean().values
    q = np.where(np.abs(np.diff(temp, prepend=temp[0])) > 12.0, 0.5, 0.95)
    gate = (p >= 0.5) & (q >= 0.7)
    return pd.DataFrame(
        {
            "Day": days,
            "Cell Temp (°C)": temp,
            "Raw SOH Estimate (%)": raw_soh,
            "Context-Expected SOH (%)": expected_soh,
            "True Synthetic SOH (%)": true_soh,
            "Persistence (P_t)": p,
            "Quality (Q_t)": q,
            "CPDU Gate": gate,
        }
    )

