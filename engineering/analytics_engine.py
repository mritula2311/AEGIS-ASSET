"""Universal Multi-Resolution Statistical, Electrical, Thermal, Efficiency, Heatmap & Anomaly Engine.

Implements deterministic calculations across Sections 1-12:
- Real backend time-resolution aggregation (hourly, daily, weekly, monthly) with ZERO silent interpolation.
- Elapsed-time OLS trend slopes with exact physical units and sample-count sufficiency guards.
- Robust distribution statistics: mean, median, min, max, std, Q1, Q3, IQR, MAD, rolling bands, box plots.
- Apparent power S = sqrt(P^2 + Q^2) & PF = P / S convention checks.
- Expanded thermal DeltaT_IGBT = T_j - T_air, T_j - T_h, T_h - T_a & efficiency eta = P_AC / P_DC * 100.
- Provisional severity ranking (formula, weights, provenance & uncertainty exposed), unit-grouped slope bars.
- 4 Heatmap generators (Inverter x Time, Correlation Pearson/Spearman, Date x Hour, Inverter x Severity).
- 8-Class Persistent Change & Anomaly Detection taxonomy.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from engineering.derating import analyze_inverter_derating, compute_efficiency_analysis
from engineering.models import detect_drift_cusum_ewma
from engineering.registry import get_threshold_policy


def _detect_stuck_series(s: pd.Series, window: int = 8) -> pd.Series:
    """Detect zero-variance flatline sensor windows (excluding legitimate zero nighttime values)."""
    vals = pd.to_numeric(s, errors="coerce")
    roll_std = vals.rolling(window, min_periods=window).std()
    return (roll_std <= 1e-6) & (vals.abs() > 0.05)

UNIT_MAP: dict[str, tuple[str, str, str]] = {
    "ac_power_kw": ("AC Active Power", "kW", "kW/day"),
    "expected_ac_kw": ("Expected AC Power", "kW", "kW/day"),
    "derating_pct": ("Derating Percentage", "%", "%/day"),
    "power_loss_kw": ("Estimated Power Loss", "kW", "kW/day"),
    "dc_power_kw": ("DC Input Power", "kW", "kW/day"),
    "dc_voltage_v": ("DC Voltage", "V", "V/day"),
    "dc_current_a": ("DC Current", "A", "A/day"),
    "reactive_power_kvar": ("Reactive Power", "kVAR", "kVAR/day"),
    "apparent_power_kva": ("Apparent Power", "kVA", "kVA/day"),
    "power_factor": ("Power Factor", "—", "1/day"),
    "efficiency_pct": ("Conversion Efficiency", "%", "%/day"),
    "junction_temp_c": ("IGBT Junction Temp", "°C", "°C/day"),
    "heatsink_temp_c": ("Heatsink Temp", "°C", "°C/day"),
    "ambient_temp_c": ("Ambient Temp", "°C", "°C/day"),
    "delta_t_igbt_c": ("IGBT Temp Rise (Tj - Tair)", "°C", "°C/day"),
    "delta_t_jc_c": ("Junction-to-Heatsink (Tj - Th)", "°C", "°C/day"),
    "delta_t_ha_c": ("Heatsink-to-Ambient (Th - Tair)", "°C", "°C/day"),
    "thermal_headroom_c": ("Thermal Headroom (Tj_max - Tj)", "°C", "°C/day"),
    "irradiance_wm2": ("POA Irradiance", "W/m²", "W/m²/day"),
    "wind_speed_ms": ("Wind Speed", "m/s", "m/s/day"),
}

RES_FREQ_MAP = {
    "hourly": "1h",
    "daily": "1D",
    "weekly": "1W",
    "monthly": "1ME",
}


def _sf(v: Any, digits: int = 4) -> float | None:
    if v is None:
        return None
    try:
        fv = float(v)
        if np.isnan(fv) or np.isinf(fv):
            return None
        return round(fv, digits)
    except Exception:
        return None


def _enrich_derived_columns(df: pd.DataFrame, cfg: dict[str, Any] | None = None) -> pd.DataFrame:
    """Compute physical derived channels strictly when ALL required measured/valid inputs exist."""
    w = df.copy()
    cfg = cfg or {}
    if "timestamp" in w:
        w["timestamp"] = pd.to_datetime(w["timestamp"], utc=True, errors="coerce")

    # Reactive & Apparent Power conventions: only from valid PF/AC power or explicit Q
    if "ac_power_kw" in w and "power_factor" in w and w["power_factor"].notna().any():
        p = pd.to_numeric(w["ac_power_kw"], errors="coerce")
        pf = pd.to_numeric(w["power_factor"], errors="coerce").clip(-1.0, 1.0)
        valid_pf = pf.abs() >= 0.1
        s_val = np.where(valid_pf, (p / pf.abs()).clip(lower=0.0), np.nan)
        q_val = np.where(valid_pf, np.sqrt(np.maximum(0.0, s_val**2 - p**2)) * np.where(pf < 0, -1.0, 1.0), np.nan)
        w["apparent_power_kva"] = pd.Series(s_val, index=w.index)
        w["reactive_power_kvar"] = pd.Series(q_val, index=w.index)
    elif "ac_power_kw" in w and "reactive_power_kvar" in w and w["reactive_power_kvar"].notna().any():
        p = pd.to_numeric(w["ac_power_kw"], errors="coerce")
        q = pd.to_numeric(w["reactive_power_kvar"], errors="coerce")
        s_val = np.sqrt(p**2 + q**2)
        w["apparent_power_kva"] = s_val
        w["power_factor"] = np.where(s_val > 0.05, p / s_val, np.nan)

    # Efficiency eta = P_AC / P_DC * 100 strictly when P_DC > 1.0 kW and P_AC valid
    if "dc_power_kw" in w and "ac_power_kw" in w and w["dc_power_kw"].notna().any():
        pdc = pd.to_numeric(w["dc_power_kw"], errors="coerce")
        pac = pd.to_numeric(w["ac_power_kw"], errors="coerce")
        w["efficiency_pct"] = np.where(pdc > 1.0, ((pac / pdc) * 100.0).clip(0.0, 100.0), np.nan)

    # Thermal differences strictly when junction/heatsink channels genuinely exist
    if "junction_temp_c" in w and w["junction_temp_c"].notna().any():
        tj = pd.to_numeric(w["junction_temp_c"], errors="coerce")
        if "ambient_temp_c" in w and w["ambient_temp_c"].notna().any():
            w["delta_t_igbt_c"] = tj - pd.to_numeric(w["ambient_temp_c"], errors="coerce")
        if "heatsink_temp_c" in w and w["heatsink_temp_c"].notna().any():
            th = pd.to_numeric(w["heatsink_temp_c"], errors="coerce")
            w["delta_t_jc_c"] = tj - th
            if "ambient_temp_c" in w and w["ambient_temp_c"].notna().any():
                w["delta_t_ha_c"] = th - pd.to_numeric(w["ambient_temp_c"], errors="coerce")
        tj_lim = cfg.get("tj_max_c") or (115.0 if "synthetic" in str(w.get("data_origin", pd.Series([" "])).iloc[0]).lower() else None)
        if tj_lim is not None:
            w["thermal_headroom_c"] = float(tj_lim) - tj

    return w


def compute_elapsed_time_trend(
    timestamps: pd.Series,
    values: pd.Series,
    param_name: str = "value",
    min_samples: int = 24,
) -> dict[str, Any]:
    """Exact OLS trend slope b = sum((t_i-t_bar)(y_i-y_bar)) / sum((t_i-t_bar)^2) over real elapsed time."""
    df_t = pd.DataFrame({"ts": pd.to_datetime(timestamps, utc=True, errors="coerce"), "y": pd.to_numeric(values, errors="coerce")}).dropna()
    n = int(len(df_t))
    _, unit, slope_unit = UNIT_MAP.get(param_name, (param_name, "", "/day"))

    if n < 3:
        return {
            "supported": False,
            "sample_count": n,
            "slope_per_day": None,
            "slope_per_hour": None,
            "slope_unit": slope_unit,
            "trend_direction": "INSUFFICIENT_DATA",
            "warning": f"Too few valid samples ({n}) to fit an elapsed-time trend.",
            "disclaimer": "Statistical trend is NOT evidence of physical irreversible degradation.",
        }

    t0 = df_t["ts"].iloc[0]
    t_days = (df_t["ts"] - t0).dt.total_seconds().to_numpy(dtype=float) / 86400.0
    t_hours = t_days * 24.0
    y = df_t["y"].to_numpy(dtype=float)

    t_bar = float(np.mean(t_days))
    y_bar = float(np.mean(y))
    dt = t_days - t_bar
    denom = float(np.sum(dt**2))
    if denom <= 1e-12:
        return {
            "supported": False,
            "sample_count": n,
            "slope_per_day": 0.0,
            "slope_per_hour": 0.0,
            "slope_unit": slope_unit,
            "trend_direction": "FLAT_ZERO_ELAPSED_TIME",
            "warning": "Elapsed time span is zero.",
            "disclaimer": "Statistical trend is NOT evidence of physical irreversible degradation.",
        }

    b_day = float(np.sum(dt * (y - y_bar)) / denom)
    b_hour = b_day / 24.0
    intercept = y_bar - b_day * t_bar
    y_hat = intercept + b_day * t_days
    resid = y - y_hat

    # 95% confidence interval for OLS slope when n >= 4
    se_b = float(np.sqrt(np.sum(resid**2) / max(1, n - 2) / denom)) if n > 3 else 0.0
    t_crit = float(stats.t.ppf(0.975, df=max(1, n - 2))) if n > 3 else 1.96
    ci_low = b_day - t_crit * se_b
    ci_high = b_day + t_crit * se_b
    p_val = float(stats.linregress(t_days, y).pvalue) if n >= 4 and np.std(y) > 1e-9 else 1.0

    # Relative materiality threshold
    scale = max(abs(float(np.std(y))), 1e-6)
    span_days = max(float(t_days.max() - t_days.min()), 1e-4)
    net_change_sigma = (b_day * span_days) / scale
    if n < min_samples:
        direction = "LOW_SAMPLE_WARNING"
    elif ci_low > 0 and net_change_sigma > 0.15:
        direction = "INCREASING"
    elif ci_high < 0 and net_change_sigma < -0.15:
        direction = "DECREASING"
    else:
        direction = "STABLE_OR_NON_SIGNIFICANT"

    return {
        "supported": True,
        "sample_count": n,
        "elapsed_days": round(span_days, 3),
        "slope_per_day": round(b_day, 5),
        "slope_per_hour": round(b_hour, 6),
        "slope_ci95_per_day": [round(ci_low, 5), round(ci_high, 5)],
        "p_value": round(p_val, 5),
        "slope_unit": slope_unit,
        "unit_hourly": f"{unit}/hour" if unit else "/hour",
        "intercept": round(intercept, 4),
        "trend_direction": direction,
        "warning": f"Low sample count ({n} < {min_samples}); treat slope cautiously." if n < min_samples else None,
        "disclaimer": "Statistical OLS trend reflects observed window slope and MUST NOT be interpreted automatically as permanent component degradation.",
    }


def compute_summary_distribution(series: pd.Series, param_name: str, z_mad_thresh: float = 3.5) -> dict[str, Any]:
    """Mean, median, min, max, std, Q1, Q3, IQR, MAD, valid & missing counts, and outlier count."""
    s_num = pd.to_numeric(series, errors="coerce")
    total = int(len(s_num))
    missing = int(s_num.isna().sum())
    valid = s_num.dropna().to_numpy(dtype=float)
    n = int(len(valid))
    disp, unit, _ = UNIT_MAP.get(param_name, (param_name, "", "/day"))

    if n == 0:
        return {
            "parameter": param_name,
            "display_name": disp,
            "unit": unit,
            "valid_count": 0,
            "missing_count": missing,
            "coverage_pct": 0.0,
            "supported": False,
        }

    med = float(np.median(valid))
    q1 = float(np.percentile(valid, 25))
    q3 = float(np.percentile(valid, 75))
    iqr = q3 - q1
    mad = float(np.median(np.abs(valid - med)))
    scale_mad = 1.4826 * mad if mad > 1e-9 else max(float(np.std(valid)), 1e-9)
    iqr_outliers = int(np.sum((valid < (q1 - 1.5 * iqr)) | (valid > (q3 + 1.5 * iqr))))
    mad_outliers = int(np.sum(np.abs(valid - med) / scale_mad > z_mad_thresh))

    return {
        "parameter": param_name,
        "display_name": disp,
        "unit": unit,
        "supported": True,
        "valid_count": n,
        "missing_count": missing,
        "coverage_pct": round(100.0 * n / max(1, total), 2),
        "mean": round(float(np.mean(valid)), 4),
        "median": round(med, 4),
        "min": round(float(np.min(valid)), 4),
        "max": round(float(np.max(valid)), 4),
        "std": round(float(np.std(valid)), 4),
        "q1": round(q1, 4),
        "q3": round(q3, 4),
        "iqr": round(iqr, 4),
        "mad": round(mad, 4),
        "iqr_outlier_count": iqr_outliers,
        "mad_outlier_count": mad_outliers,
    }


def compute_time_resolution_stats(
    df: pd.DataFrame,
    param_name: str,
    resolution: str = "daily",
    rolling_window: int = 7,
    z_mad_thresh: float = 3.5,
) -> dict[str, Any]:
    """Real backend datetime bucket aggregation with IQR/MAD/boxplot/moving trends & ZERO silent interpolation."""
    res_key = resolution if resolution in RES_FREQ_MAP else "daily"
    freq = RES_FREQ_MAP[res_key]
    disp, unit, slope_unit = UNIT_MAP.get(param_name, (param_name, "", "/day"))

    if df.empty or "timestamp" not in df or param_name not in df or not df[param_name].notna().any():
        return {
            "supported": False,
            "parameter": param_name,
            "display_name": disp,
            "unit": unit,
            "resolution": res_key,
            "reason": f"Required parameter `{param_name}` is absent or completely missing in this dataset/window.",
            "buckets": [],
            "boxplots": [],
            "summary": compute_summary_distribution(pd.Series(dtype=float), param_name),
            "trend": {},
        }

    work = df[["timestamp", param_name]].copy()
    work["timestamp"] = pd.to_datetime(work["timestamp"], utc=True, errors="coerce")
    work["val"] = pd.to_numeric(work[param_name], errors="coerce")
    work = work.dropna(subset=["timestamp"]).sort_values("timestamp")
    total_obs = int(len(work))
    valid_obs = int(work["val"].notna().sum())
    missing_obs = total_obs - valid_obs

    summary = compute_summary_distribution(work["val"], param_name, z_mad_thresh=z_mad_thresh)
    trend = compute_elapsed_time_trend(work["timestamp"], work["val"], param_name=param_name)

    if res_key == "hourly":
        work["bucket"] = work["timestamp"].dt.floor("h")
    else:
        ts_naive = work["timestamp"].dt.tz_localize(None)
        work["bucket"] = ts_naive.dt.to_period(freq.replace("1", "").replace("ME", "M")).dt.start_time.dt.tz_localize("UTC")
    buckets: list[dict[str, Any]] = []
    boxplots: list[dict[str, Any]] = []

    for b_ts, grp in work.groupby("bucket", sort=True):
        raw_vals = grp["val"].to_numpy(dtype=float)
        mask = ~np.isnan(raw_vals)
        vals = raw_vals[mask]
        n_v = int(len(vals))
        n_m = int(len(raw_vals) - n_v)
        label = str(b_ts)[:16] if res_key == "hourly" else str(b_ts)[:10]
        if n_v == 0:
            continue
        med = float(np.median(vals))
        q1 = float(np.percentile(vals, 25))
        q3 = float(np.percentile(vals, 75))
        iqr = q3 - q1
        mad = float(np.median(np.abs(vals - med)))
        scale_mad = 1.4826 * mad if mad > 1e-9 else max(float(np.std(vals)), 1e-9)
        anom_cnt = int(np.sum(np.abs(vals - med) / scale_mad > z_mad_thresh))
        buckets.append({
            "timestamp": label,
            "mean": round(float(np.mean(vals)), 4),
            "median": round(med, 4),
            "min": round(float(np.min(vals)), 4),
            "max": round(float(np.max(vals)), 4),
            "std": round(float(np.std(vals)), 4),
            "q1": round(q1, 4),
            "q3": round(q3, 4),
            "iqr": round(iqr, 4),
            "mad": round(mad, 4),
            "valid_count": n_v,
            "missing_count": n_m,
            "anomaly_count": anom_cnt,
        })
        boxplots.append({"label": label, "box": [round(float(np.min(vals)), 4), round(q1, 4), round(med, 4), round(q3, 4), round(float(np.max(vals)), 4)]})

    if buckets:
        bdf = pd.DataFrame(buckets)
        win = max(2, min(rolling_window, len(bdf)))
        bdf["moving_avg"] = bdf["mean"].rolling(win, min_periods=1).mean().round(4)
        bdf["moving_median"] = bdf["median"].rolling(win, min_periods=1).median().round(4)
        bdf["rolling_iqr"] = bdf["iqr"].rolling(win, min_periods=1).mean().round(4)
        bdf["rolling_mad"] = bdf["mad"].rolling(win, min_periods=1).mean().round(4)
        if trend.get("supported") and trend.get("slope_per_day") is not None:
            t_b = pd.to_datetime(bdf["timestamp"], utc=True, errors="coerce")
            t0 = pd.to_datetime(work["timestamp"].iloc[0], utc=True)
            el_d = ((t_b - t0).dt.total_seconds() / 86400.0).fillna(0.0)
            bdf["ols_trend"] = (float(trend["intercept"]) + float(trend["slope_per_day"]) * el_d).round(4)
        buckets = bdf.to_dict(orient="records")

    # Limit returned plot buckets cleanly to <= 360 chronologically strided or recent points while preserving exact totals
    step = max(1, len(buckets) // 360)
    return {
        "supported": True,
        "parameter": param_name,
        "display_name": disp,
        "unit": unit,
        "slope_unit": slope_unit,
        "resolution": res_key,
        "metadata": {
            "aggregation_method": f"UTC floor/period bucket ({res_key}) — mean, median, quartiles, IQR & MAD computed strictly on non-null samples",
            "valid_observations": valid_obs,
            "missing_observations": missing_obs,
            "data_coverage_pct": round(100.0 * valid_obs / max(1, total_obs), 2),
            "timezone": "UTC",
            "aggregation_window": f"{work['timestamp'].min().isoformat()[:19]}Z to {work['timestamp'].max().isoformat()[:19]}Z",
            "outlier_treatment": f"Included in distribution metrics; flagged when |x - median| / (1.4826 * MAD) > {z_mad_thresh} or outside 1.5*IQR fences",
            "missing_value_treatment": "Never silently interpolated; NaNs excluded from denominators and counted in missing_count",
        },
        "summary": summary,
        "trend": trend,
        "buckets": buckets[::step],
        "boxplots": boxplots[::step][:80],
    }


def _scatter_bundle(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    group_col: str = "inverter_id",
    max_points: int = 450,
) -> dict[str, Any]:
    if df.empty or x_col not in df or y_col not in df or not df[x_col].notna().any() or not df[y_col].notna().any():
        return {"supported": False, "x_col": x_col, "y_col": y_col, "reason": f"Requires both `{x_col}` and `{y_col}`."}

    cols = [x_col, y_col] + ([group_col] if group_col in df else [])
    sub = df[cols].dropna(subset=[x_col, y_col]).copy()
    if len(sub) < 5:
        return {"supported": False, "x_col": x_col, "y_col": y_col, "reason": f"Insufficient paired observations ({len(sub)})."}

    x_arr = pd.to_numeric(sub[x_col], errors="coerce").to_numpy(dtype=float)
    y_arr = pd.to_numeric(sub[y_col], errors="coerce").to_numpy(dtype=float)
    r_p, p_val = stats.pearsonr(x_arr, y_arr) if np.std(x_arr) > 1e-9 and np.std(y_arr) > 1e-9 else (0.0, 1.0)
    slope, intercept = (stats.linregress(x_arr, y_arr)[:2] if len(sub) >= 24 and p_val < 0.05 and np.std(x_arr) > 1e-9 else (None, None))

    step = max(1, len(sub) // max_points)
    pts = []
    for _, row in sub.iloc[::step].iterrows():
        pts.append({
            "x": _sf(row[x_col], 3),
            "y": _sf(row[y_col], 3),
            "group": str(row[group_col]) if group_col in row and pd.notna(row[group_col]) else "Asset",
        })

    line_pts = []
    if slope is not None and intercept is not None:
        xmin, xmax = float(np.min(x_arr)), float(np.max(x_arr))
        line_pts = [[round(xmin, 3), round(intercept + slope * xmin, 3)], [round(xmax, 3), round(intercept + slope * xmax, 3)]]

    _, ux, _ = UNIT_MAP.get(x_col, (x_col, "", ""))
    _, uy, _ = UNIT_MAP.get(y_col, (y_col, "", ""))
    return {
        "supported": True,
        "x_col": x_col,
        "y_col": y_col,
        "x_unit": ux,
        "y_unit": uy,
        "sample_count": int(len(sub)),
        "pearson_r": round(float(r_p), 4),
        "p_value": round(float(p_val), 5),
        "regression_slope": round(float(slope), 5) if slope is not None else None,
        "regression_line": line_pts,
        "points": pts,
        "note": "Correlation reflects empirical co-variation and does NOT imply standalone physical causality.",
    }


def compute_electrical_analytics(df: pd.DataFrame, resolution: str = "daily") -> dict[str, Any]:
    w = _enrich_derived_columns(df)
    if "timestamp" in w:
        t0 = pd.to_datetime(w["timestamp"], utc=True, errors="coerce").min()
        w["operating_duration_h"] = ((pd.to_datetime(w["timestamp"], utc=True, errors="coerce") - t0).dt.total_seconds() / 3600.0).round(2)

    active = compute_time_resolution_stats(w, "ac_power_kw", resolution=resolution)
    reactive = compute_time_resolution_stats(w, "reactive_power_kvar", resolution=resolution)
    apparent = compute_time_resolution_stats(w, "apparent_power_kva", resolution=resolution)
    pf = compute_time_resolution_stats(w, "power_factor", resolution=resolution)

    scatters = {
        "ac_vs_irradiance": _scatter_bundle(w, "irradiance_wm2", "ac_power_kw"),
        "ac_vs_ambient": _scatter_bundle(w, "ambient_temp_c", "ac_power_kw"),
        "ac_vs_reactive": _scatter_bundle(w, "reactive_power_kvar", "ac_power_kw"),
        "ac_vs_dc_voltage": _scatter_bundle(w, "dc_voltage_v", "ac_power_kw"),
        "ac_vs_dc_current": _scatter_bundle(w, "dc_current_a", "ac_power_kw"),
        "ac_vs_duration": _scatter_bundle(w, "operating_duration_h", "ac_power_kw"),
        "ac_vs_temp_rise": _scatter_bundle(w, "delta_t_igbt_c", "ac_power_kw"),
        "pf_vs_ac": _scatter_bundle(w, "ac_power_kw", "power_factor"),
        "reactive_vs_pf": _scatter_bundle(w, "power_factor", "reactive_power_kvar"),
    }
    return {
        "active_power": active,
        "reactive_power": reactive,
        "apparent_power": apparent,
        "power_factor": pf,
        "apparent_power_formula": "S = sqrt(P^2 + Q^2), PF = P / S (balanced AC metering convention)",
        "scatters": scatters,
    }


def compute_expanded_thermal_analytics(
    df: pd.DataFrame,
    cfg: dict[str, Any] | None = None,
    resolution: str = "daily",
    is_synthetic: bool = False,
) -> dict[str, Any]:
    w = _enrich_derived_columns(df, cfg=cfg)
    has_tj = "junction_temp_c" in w and w["junction_temp_c"].notna().any()

    ambient = compute_time_resolution_stats(w, "ambient_temp_c", resolution=resolution)
    tj = compute_time_resolution_stats(w, "junction_temp_c", resolution=resolution)
    dt_igbt = compute_time_resolution_stats(w, "delta_t_igbt_c", resolution=resolution)
    dt_jc = compute_time_resolution_stats(w, "delta_t_jc_c", resolution=resolution)
    dt_ha = compute_time_resolution_stats(w, "delta_t_ha_c", resolution=resolution)
    th = compute_time_resolution_stats(w, "heatsink_temp_c", resolution=resolution)
    headroom = compute_time_resolution_stats(w, "thermal_headroom_c", resolution=resolution)

    scatters = {
        "ac_vs_tj": _scatter_bundle(w, "ac_power_kw", "junction_temp_c") if has_tj else {"supported": False, "reason": "IGBT junction_temp_c absent; withheld."},
        "ac_vs_delta_t_igbt": _scatter_bundle(w, "ac_power_kw", "delta_t_igbt_c") if has_tj else {"supported": False, "reason": "ΔT_IGBT = Tj - Tair requires junction_temp_c."},
        "tj_vs_ambient": _scatter_bundle(w, "ambient_temp_c", "junction_temp_c") if has_tj else {"supported": False, "reason": "Requires junction_temp_c."},
        "heatsink_vs_tj": _scatter_bundle(w, "heatsink_temp_c", "junction_temp_c") if has_tj else {"supported": False, "reason": "Requires heatsink_temp_c & junction_temp_c."},
        "headroom_vs_ac": _scatter_bundle(w, "ac_power_kw", "thermal_headroom_c") if has_tj else {"supported": False, "reason": "Requires junction_temp_c & Tj_max."},
        "reactive_vs_delta_t": _scatter_bundle(w, "reactive_power_kvar", "delta_t_igbt_c") if has_tj else {"supported": False, "reason": "Requires Q and Tj."},
        "ac_vs_ambient": _scatter_bundle(w, "ambient_temp_c", "ac_power_kw"),
    }

    return {
        "thermal_supported": bool(has_tj),
        "is_synthetic_proxy": bool(is_synthetic),
        "provenance": "SIMULATED" if is_synthetic else ("MEASURED" if has_tj else "UNKNOWN"),
        "equations": {
            "delta_t_igbt": "ΔT_IGBT = T_j - T_air [°C]",
            "delta_t_jc": "ΔT_jc = T_j - T_h [°C]",
            "delta_t_ha": "ΔT_ha = T_h - T_air [°C]",
            "rth_note": "Thermal resistance R_th = ΔT / P_loss is NOT inferred without verified steady-state P_loss.",
        },
        "series_stats": {
            "ambient_temp_c": ambient,
            "junction_temp_c": tj,
            "delta_t_igbt_c": dt_igbt,
            "delta_t_jc_c": dt_jc,
            "delta_t_ha_c": dt_ha,
            "heatsink_temp_c": th,
            "thermal_headroom_c": headroom,
        },
        "scatters": scatters,
    }


def compute_expanded_efficiency_analytics(df: pd.DataFrame, resolution: str = "daily", is_synthetic: bool = False) -> dict[str, Any]:
    w = _enrich_derived_columns(df)
    has_eff = "efficiency_pct" in w and w["efficiency_pct"].notna().sum() >= 5
    eff_stats = compute_time_resolution_stats(w, "efficiency_pct", resolution=resolution)
    daily_stats = compute_time_resolution_stats(w, "efficiency_pct", resolution="daily")
    weekly_stats = compute_time_resolution_stats(w, "efficiency_pct", resolution="weekly")

    scatters = {
        "eff_vs_ac": _scatter_bundle(w, "ac_power_kw", "efficiency_pct") if has_eff else {"supported": False, "reason": "Requires dc_power_kw."},
        "eff_vs_reactive": _scatter_bundle(w, "reactive_power_kvar", "efficiency_pct") if has_eff else {"supported": False, "reason": "Requires dc_power_kw & PF/Q."},
        "eff_vs_ambient": _scatter_bundle(w, "ambient_temp_c", "efficiency_pct") if has_eff else {"supported": False, "reason": "Requires dc_power_kw."},
        "eff_vs_delta_t": _scatter_bundle(w, "delta_t_igbt_c", "efficiency_pct") if has_eff else {"supported": False, "reason": "Requires dc_power_kw & Tj."},
    }
    return {
        "supported": bool(has_eff),
        "is_synthetic_proxy": bool(is_synthetic),
        "provenance": "SIMULATED" if is_synthetic else ("DERIVED" if has_eff else "UNKNOWN"),
        "equation": "η = (P_AC / P_DC) × 100 [%] — valid only when simultaneous DC and AC power > 1.0 kW",
        "degradation_disclaimer": "Downward efficiency slope MUST be evaluated against irradiance, part-load curve, ambient temperature & sensor quality before inferring irreversible degradation.",
        "resolution_stats": eff_stats,
        "daily_stats": daily_stats,
        "weekly_stats": weekly_stats,
        "scatters": scatters,
    }


def detect_persistent_anomalies(df: pd.DataFrame, dataset_id: str, is_synthetic: bool = False) -> dict[str, Any]:
    """8-Class Persistent Change & Anomaly Taxonomy distinguishing transient outliers, regime steps, drift & DQ issues."""
    if df.empty or "timestamp" not in df:
        return {"events": [], "taxonomy_counts": {}, "synthetic_flag": is_synthetic}

    work = _enrich_derived_columns(df)
    work["timestamp"] = pd.to_datetime(work["timestamp"], utc=True, errors="coerce")
    work = work.dropna(subset=["timestamp"]).sort_values("timestamp")
    invs = sorted(work["inverter_id"].dropna().unique().tolist()) if "inverter_id" in work else ["Asset"]

    events: list[dict[str, Any]] = []
    signals_to_scan = [c for c in ["ac_power_kw", "derating_pct", "ambient_temp_c", "junction_temp_c", "efficiency_pct"] if c in work and work[c].notna().sum() >= 20]

    for inv in invs:
        sub = work[work["inverter_id"] == inv].copy() if "inverter_id" in work else work.copy()
        for sig in signals_to_scan:
            s = pd.to_numeric(sub[sig], errors="coerce")
            valid_idx = s.dropna().index
            if len(valid_idx) < 20:
                continue
            vals = s.loc[valid_idx].to_numpy(dtype=float)
            ts = sub.loc[valid_idx, "timestamp"].reset_index(drop=True)
            med = float(np.median(vals))
            mad = float(np.median(np.abs(vals - med)))
            scale = max(1.4826 * mad, 1e-4)
            z = np.abs(vals - med) / scale
            anom_mask = z > 3.5

            # Extract contiguous anomaly runs -> classify 1/2/3/4
            runs: list[tuple[int, int]] = []
            start_i = None
            for i, flag in enumerate(anom_mask):
                if flag and start_i is None:
                    start_i = i
                elif not flag and start_i is not None:
                    runs.append((start_i, i - 1))
                    start_i = None
            if start_i is not None:
                runs.append((start_i, len(anom_mask) - 1))

            repeated_24h = len(runs) >= 3
            for s_idx, e_idx in runs[:8]:
                length = e_idx - s_idx + 1
                t_start = ts.iloc[s_idx]
                t_end = ts.iloc[e_idx]
                dur_min = round(float((t_end - t_start).total_seconds() / 60.0), 1)
                dev = float(np.max(np.abs(vals[s_idx : e_idx + 1] - med)))
                if length == 1:
                    cls = "SINGLE_POINT_OUTLIER"
                    pers = "TRANSIENT_1_STEP"
                    req_inv = False
                elif length <= 3:
                    cls = "REPEATED_ANOMALY" if repeated_24h else "SHORT_DURATION_ANOMALY"
                    pers = f"REPEATED ({len(runs)} runs)" if repeated_24h else f"SHORT ({length} steps)"
                    req_inv = repeated_24h
                elif sig == "derating_pct" and length >= 6 and np.mean(vals[s_idx : e_idx + 1]) > 15.0:
                    cls = "POSSIBLE_DEGRADATION_PATTERN"
                    pers = f"PERSISTENT ({length} steps >= 6)"
                    req_inv = True
                else:
                    cls = "PERSISTENT_ABNORMAL_CONDITION"
                    pers = f"PERSISTENT ({length} steps)"
                    req_inv = True

                events.append({
                    "event_class": cls,
                    "asset_id": inv,
                    "parameter": sig,
                    "method": "Rolling Median + MAD (z > 3.5) + Persistence Window",
                    "start_time": t_start.isoformat()[:19] + "Z",
                    "end_time": t_end.isoformat()[:19] + "Z",
                    "duration_minutes": dur_min,
                    "affected_observations": length,
                    "baseline": round(med, 3),
                    "deviation_magnitude": round(dev, 3),
                    "severity": "HIGH" if length >= 6 else ("MEDIUM" if length >= 2 or repeated_24h else "LOW"),
                    "persistence_status": pers,
                    "evidence_reference": f"{dataset_id}:{sig} [{t_start.isoformat()[:16]}]",
                    "confidence": "MODERATE (Statistical MAD)" if length >= 3 else "LOW_TRANSIENT",
                    "requires_investigation": req_inv,
                    "synthetic_flag": is_synthetic,
                })

            # 5 & 6. Sudden Regime Change & Gradual Trend Change via detect_drift_cusum_ewma
            resid_s = pd.to_numeric(s.loc[valid_idx], errors="coerce") - med
            drift = detect_drift_cusum_ewma(resid_s)
            ewma_cnt = int(drift.get("ewma_flagged_count", 0))
            cusum_cnt = int(drift.get("cusum_flagged_count", 0))
            if ewma_cnt > 0:
                ewma_arr = np.asarray(drift.get("ewma_series", [0.0]), dtype=float)
                events.append({
                    "event_class": "GRADUAL_TREND_CHANGE",
                    "asset_id": inv,
                    "parameter": sig,
                    "method": "EWMA Sustained Drift Detector",
                    "start_time": ts.iloc[max(0, len(ts) - 24)].isoformat()[:19] + "Z",
                    "end_time": ts.iloc[-1].isoformat()[:19] + "Z",
                    "duration_minutes": round(float((ts.iloc[-1] - ts.iloc[max(0, len(ts) - 24)]).total_seconds() / 60.0), 1),
                    "affected_observations": ewma_cnt,
                    "baseline": round(med, 3),
                    "deviation_magnitude": round(float(np.max(np.abs(ewma_arr))), 3),
                    "severity": "MEDIUM",
                    "persistence_status": f"SUSTAINED_EWMA_DRIFT ({ewma_cnt} pts)",
                    "evidence_reference": f"EWMA_max_z={round(float(np.max(np.abs(ewma_arr))), 2)}",
                    "confidence": "MODERATE",
                    "requires_investigation": True,
                    "synthetic_flag": is_synthetic,
                })
            if cusum_cnt > 0:
                cus_arr = np.asarray(drift.get("cusum_max_series", [0.0]), dtype=float)
                events.append({
                    "event_class": "SUDDEN_REGIME_CHANGE",
                    "asset_id": inv,
                    "parameter": sig,
                    "method": "Two-Sided CUSUM Step Change",
                    "start_time": ts.iloc[max(0, len(ts) - 12)].isoformat()[:19] + "Z",
                    "end_time": ts.iloc[-1].isoformat()[:19] + "Z",
                    "duration_minutes": round(float((ts.iloc[-1] - ts.iloc[max(0, len(ts) - 12)]).total_seconds() / 60.0), 1),
                    "affected_observations": cusum_cnt,
                    "baseline": round(med, 3),
                    "deviation_magnitude": round(float(np.max(cus_arr)), 3),
                    "severity": "HIGH",
                    "persistence_status": f"CUSUM_STEP_EXCEEDANCE ({cusum_cnt} pts)",
                    "evidence_reference": f"CUSUM_max={round(float(np.max(cus_arr)), 2)}",
                    "confidence": "MODERATE",
                    "requires_investigation": True,
                    "synthetic_flag": is_synthetic,
                })

            # 8. Stuck Sensor / DQ Fault
            stuck = _detect_stuck_series(s.loc[valid_idx])
            if int(stuck.sum()) > 0:
                events.append({
                    "event_class": "SENSOR_FAULT_OR_DQ_ISSUE",
                    "asset_id": inv,
                    "parameter": sig,
                    "method": "Zero-Variance Rolling Window Flatline Check",
                    "start_time": ts.iloc[0].isoformat()[:19] + "Z",
                    "end_time": ts.iloc[-1].isoformat()[:19] + "Z",
                    "duration_minutes": 0.0,
                    "affected_observations": int(stuck.sum()),
                    "baseline": round(med, 3),
                    "deviation_magnitude": 0.0,
                    "severity": "HIGH",
                    "persistence_status": "FLATLINE_SENSOR_FAULT",
                    "evidence_reference": f"stuck_samples={int(stuck.sum())}",
                    "confidence": "HIGH_DQ_CHECK",
                    "requires_investigation": True,
                    "synthetic_flag": is_synthetic,
                })

    counts: dict[str, int] = {}
    for ev in events:
        counts[ev["event_class"]] = counts.get(ev["event_class"], 0) + 1

    return {
        "events": events[:120],
        "taxonomy_counts": counts,
        "synthetic_flag": is_synthetic,
        "provenance_note": "SIMULATED fault/anomaly indicators — NOT observed field faults" if is_synthetic else "Derived from MEASURED_PUBLIC operational telemetry",
    }


def compute_heatmaps(
    df: pd.DataFrame,
    resolution: str = "daily",
    heatmap_metric: str = "ac_power_kw",
    corr_method: str = "pearson",
    severity_rows: list[dict[str, Any]] | None = None,
    anomaly_events: list[dict[str, Any]] | None = None,
    is_synthetic: bool = False,
    cfg: dict[str, Any] | None = None,
    dataset_id: str = "zenodo_17775544",
) -> dict[str, Any]:
    """Generate all 8 Section 6 Heatmaps + existing 4 heatmaps cleanly from verified signals (never silent zero fill)."""
    w = _enrich_derived_columns(df)
    w["timestamp"] = pd.to_datetime(w["timestamp"], utc=True, errors="coerce")
    w = w.dropna(subset=["timestamp"]).sort_values("timestamp")
    invs = sorted(w["inverter_id"].dropna().unique().tolist()) if "inverter_id" in w else ["Asset"]

    # 8A. Inverter x Time Heatmap
    metric = heatmap_metric if (heatmap_metric in w and w[heatmap_metric].notna().any()) else ("ac_power_kw" if "ac_power_kw" in w else "top_oil_temp_c")
    freq_label = "hourly" if resolution == "hourly" else ("weekly" if resolution == "weekly" else "daily")
    if freq_label == "hourly":
        w["t_bucket"] = w["timestamp"].dt.floor("h").astype(str).str.slice(0, 16)
    elif freq_label == "weekly":
        w["t_bucket"] = w["timestamp"].dt.tz_localize(None).dt.to_period("W").dt.start_time.astype(str).str.slice(0, 10)
    else:
        w["t_bucket"] = w["timestamp"].dt.date.astype(str)

    tbuckets = sorted(w["t_bucket"].unique().tolist())
    step = max(1, len(tbuckets) // 45)
    t_cols = tbuckets[::step]
    inv_time_cells = []
    fleet_series: dict[str, list[float | None]] = {}
    if metric in w:
        grp = w[w["t_bucket"].isin(t_cols)].groupby(["inverter_id", "t_bucket"], observed=True)[metric].mean() if "inverter_id" in w else w[w["t_bucket"].isin(t_cols)].groupby("t_bucket")[metric].mean()
        for r_i, inv in enumerate(invs):
            arr_inv: list[float | None] = []
            for c_i, tb in enumerate(t_cols):
                v = grp.get((inv, tb) if "inverter_id" in w else tb, np.nan)
                if pd.notna(v):
                    fv = round(float(v), 3)
                    inv_time_cells.append([c_i, r_i, fv])
                    arr_inv.append(fv)
                else:
                    arr_inv.append(None)
            fleet_series[str(inv)] = arr_inv

    # 8B. Parameter Correlation Heatmap (Pearson or Spearman with sample counts)
    cand_vars = [c for c in [
        "ac_power_kw", "reactive_power_kvar", "apparent_power_kva", "power_factor",
        "irradiance_wm2", "ambient_temp_c", "dc_voltage_v", "dc_current_a",
        "efficiency_pct", "junction_temp_c", "delta_t_igbt_c", "derating_pct", "top_oil_temp_c",
    ] if c in w and w[c].notna().sum() >= 15]
    cm = "spearman" if corr_method.lower() == "spearman" else "pearson"
    corr_mat = w[cand_vars].corr(method=cm) if len(cand_vars) >= 2 else pd.DataFrame()
    corr_cells = []
    corr_pairs = []
    for i, c1 in enumerate(cand_vars):
        for j, c2 in enumerate(cand_vars):
            val = float(corr_mat.loc[c1, c2]) if c1 in corr_mat and c2 in corr_mat and pd.notna(corr_mat.loc[c1, c2]) else None
            n_pair = int(w[[c1, c2]].dropna().shape[0])
            if val is not None:
                corr_cells.append([j, i, round(val, 3)])
                if i < j:
                    corr_pairs.append({"x": c1, "y": c2, "corr": round(val, 3), "n_samples": n_pair})

    # 8C. Date x Hour-of-Day Operating Heatmap
    w["date_str"] = w["timestamp"].dt.date.astype(str)
    w["hour_num"] = w["timestamp"].dt.hour
    dates_all = sorted(w["date_str"].unique().tolist())
    d_step = max(1, len(dates_all) // 30)
    dates_sel = dates_all[-30:] if len(dates_all) <= 60 else dates_all[::d_step][:30]
    hours_sel = [f"{h:02d}" for h in range(24)]
    date_hour_cells = []
    if metric in w:
        dh = w[w["date_str"].isin(dates_sel)].groupby(["date_str", "hour_num"])[metric].mean()
        for r_i, dt_s in enumerate(dates_sel):
            for c_i in range(24):
                v = dh.get((dt_s, c_i), np.nan)
                if pd.notna(v):
                    date_hour_cells.append([c_i, r_i, round(float(v), 3)])

    # 8D. Inverter x Severity Indicators Heatmap
    sev_cols = ["derating_norm", "efficiency_drop_norm", "anomaly_norm", "dq_deficit_norm", "thermal_norm"]
    sev_labels = ["Derating %", "Efficiency Drop", "Anomaly Freq", "DQ Deficit", "Thermal Dev"]
    sev_cells = []
    srows = severity_rows or []
    for r_i, row in enumerate(srows):
        for c_i, key in enumerate(sev_cols):
            val = row.get("normalized_indicators", {}).get(key)
            if val is not None:
                sev_cells.append([c_i, r_i, round(float(val), 3)])

    # 8E (Section 6 #1). Inverter x Hour-of-Day Derating (%) Heatmap (missing/night cells kept absent)
    inv_hr_der_cells: list[list[Any]] = []
    der_hm_supported = False
    if "derating_pct" not in w and {"ac_power_kw", "irradiance_wm2", "ambient_temp_c"}.issubset(w.columns):
        policy = get_threshold_policy()
        der_parts = []
        for inv in invs:
            sub_d = w[w["inverter_id"] == inv].copy() if "inverter_id" in w else w.copy()
            der_res = analyze_inverter_derating(sub_d, asset_config=cfg or {}, dataset_id=dataset_id, policy=policy)
            if der_res.get("supported") and der_res.get("frame") is not None:
                der_parts.append(der_res["frame"])
        if der_parts:
            w = pd.concat(der_parts, ignore_index=True)
            w["timestamp"] = pd.to_datetime(w["timestamp"], utc=True, errors="coerce")
            w["hour_num"] = w["timestamp"].dt.hour
    if "derating_pct" in w and w["derating_pct"].notna().any() and "inverter_id" in w:
        der_hm_supported = True
        d_sub = w.copy()
        d_sub["derating_pos"] = pd.to_numeric(d_sub["derating_pct"], errors="coerce").clip(lower=0.0)
        grp_der = d_sub.groupby(["inverter_id", "hour_num"], observed=True)["derating_pos"].mean()
        for r_i, inv in enumerate(invs):
            for c_i in range(24):
                v = grp_der.get((inv, c_i), np.nan)
                if pd.notna(v):
                    inv_hr_der_cells.append([c_i, r_i, round(float(v), 2)])

    # 8F (Section 6 #2). Inverter x Day-of-Week Efficiency (%) Heatmap (withheld unless dc_power_kw -> efficiency_pct exists)
    weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    inv_dow_eff_cells: list[list[Any]] = []
    eff_hm_supported = bool("efficiency_pct" in w and w["efficiency_pct"].notna().sum() >= 10)
    if eff_hm_supported and "inverter_id" in w:
        w_dow = w.copy()
        w_dow["dow"] = w_dow["timestamp"].dt.dayofweek
        grp_eff = w_dow.groupby(["inverter_id", "dow"], observed=True)["efficiency_pct"].mean()
        for r_i, inv in enumerate(invs):
            for c_i in range(7):
                v = grp_eff.get((inv, c_i), np.nan)
                if pd.notna(v):
                    inv_dow_eff_cells.append([c_i, r_i, round(float(v), 2)])

    # 8G (Section 6 #3). Inverter x Hour-of-Day Temperature Heatmap (prefer IGBT Tj if present, else measured Ambient Ta)
    temp_col = "junction_temp_c" if ("junction_temp_c" in w and w["junction_temp_c"].notna().sum() >= 10) else ("ambient_temp_c" if "ambient_temp_c" in w and w["ambient_temp_c"].notna().any() else None)
    inv_hr_temp_cells: list[list[Any]] = []
    if temp_col and "inverter_id" in w:
        grp_tmp = w.groupby(["inverter_id", "hour_num"], observed=True)[temp_col].mean()
        for r_i, inv in enumerate(invs):
            for c_i in range(24):
                v = grp_tmp.get((inv, c_i), np.nan)
                if pd.notna(v):
                    inv_hr_temp_cells.append([c_i, r_i, round(float(v), 2)])

    # 8H (Section 6 #4 & #5). Inverter x Anomaly Occurrence & Persistent Anomaly Heatmaps
    evs = anomaly_events or []
    all_classes = sorted(list({e["event_class"] for e in evs})) or ["PERSISTENT_ABNORMAL_CONDITION", "REPEATED_ANOMALY", "POSSIBLE_DEGRADATION_PATTERN"]
    persist_classes = [c for c in all_classes if c not in ("SINGLE_POINT_OUTLIER", "SHORT_DURATION_ANOMALY")] or all_classes
    inv_anom_cells: list[list[Any]] = []
    inv_persist_cells: list[list[Any]] = []
    for r_i, inv in enumerate(invs):
        for c_i, cls_name in enumerate(all_classes):
            cnt = sum(1 for e in evs if str(e.get("asset_id")) == str(inv) and e.get("event_class") == cls_name)
            inv_anom_cells.append([c_i, r_i, int(cnt)])
        for c_i, cls_name in enumerate(persist_classes):
            cnt_p = sum(1 for e in evs if str(e.get("asset_id")) == str(inv) and e.get("event_class") == cls_name)
            inv_persist_cells.append([c_i, r_i, int(cnt_p)])

    # 8I (Section 6 #8). Inverter x Signal Missing-Data & Signal-Quality Deficit Heatmap (%)
    dq_cols = [c for c in ["ac_power_kw", "irradiance_wm2", "ambient_temp_c", "dc_power_kw", "reactive_power_kvar", "junction_temp_c", "heatsink_temp_c", "wind_speed_ms"] if c in w.columns or c in ("dc_power_kw", "junction_temp_c", "heatsink_temp_c")]
    dq_cells: list[list[Any]] = []
    for r_i, inv in enumerate(invs):
        sub_i = w[w["inverter_id"] == inv] if "inverter_id" in w else w
        n_rows = max(len(sub_i), 1)
        for c_i, sig in enumerate(dq_cols):
            miss_pct = 100.0 if sig not in sub_i.columns else 100.0 * float(sub_i[sig].isna().sum()) / n_rows
            dq_cells.append([c_i, r_i, round(miss_pct, 1)])

    return {
        "metric": metric,
        "metric_unit": UNIT_MAP.get(metric, (metric, "", ""))[1],
        "timezone": "UTC",
        "interpolation_policy": "NONE (Missing buckets remain explicitly absent; never zero-filled)",
        "inverter_time": {"rows": invs, "cols": t_cols, "cells": inv_time_cells, "fleet_series": fleet_series},
        "correlation": {
            "method": cm,
            "variables": cand_vars,
            "cells": corr_cells,
            "pair_samples": sorted(corr_pairs, key=lambda x: -abs(x["corr"]))[:25],
            "caution": "Correlation shows linear/rank association only — NEVER treat statistical correlation as physical causation.",
        },
        "date_hour": {"rows": dates_sel, "cols": hours_sel, "cells": date_hour_cells},
        "severity_matrix": {"rows": [r["inverter_id"] for r in srows], "cols": sev_labels, "cells": sev_cells},
        "inv_hour_derating": {
            "supported": der_hm_supported,
            "rows": invs,
            "cols": hours_sel,
            "cells": inv_hr_der_cells,
            "provenance": "SIMULATED" if is_synthetic else "DERIVED",
        },
        "inv_weekday_efficiency": {
            "supported": eff_hm_supported,
            "rows": invs,
            "cols": weekdays,
            "cells": inv_dow_eff_cells,
            "provenance": "SIMULATED" if (is_synthetic and eff_hm_supported) else ("DERIVED" if eff_hm_supported else "UNAVAILABLE"),
            "reason": None if eff_hm_supported else "Conversion efficiency heatmap UNAVAILABLE: measured dc_power_kw absent.",
        },
        "inv_hour_temp": {
            "supported": temp_col is not None,
            "signal": temp_col,
            "rows": invs,
            "cols": hours_sel,
            "cells": inv_hr_temp_cells,
            "provenance": "SIMULATED" if (is_synthetic and temp_col == "junction_temp_c") else ("MEASURED" if temp_col else "UNAVAILABLE"),
        },
        "inv_anomaly_occurrence": {
            "rows": invs,
            "cols": all_classes,
            "cells": inv_anom_cells,
            "provenance": "SIMULATED" if is_synthetic else "DERIVED",
        },
        "inv_persistent_anomaly": {
            "rows": invs,
            "cols": persist_classes,
            "cells": inv_persist_cells,
            "provenance": "SIMULATED" if is_synthetic else "DERIVED",
        },
        "missing_data_dq": {
            "rows": invs,
            "cols": [UNIT_MAP.get(c, (c,))[0] for c in dq_cols],
            "signal_keys": dq_cols,
            "cells": dq_cells,
            "provenance": "MEASURED" if not is_synthetic else "SIMULATED",
        },
    }


def compute_driver_effects(df: pd.DataFrame, is_synthetic: bool = False) -> dict[str, Any]:
    """Quantify standardized OLS effect (beta), Pearson r & marginal sensitivity of 4 key physical drivers:
    1. Active Power (ac_power_kw)
    2. Reactive Power (reactive_power_kvar)
    3. Site / Ambient Temp (ambient_temp_c)
    4. IGBT Junction Temp (junction_temp_c)
    against Derating %, Conversion Efficiency %, and Power Loss (kW).
    """
    w = _enrich_derived_columns(df)
    drivers = [
        ("ac_power_kw", "Active Power P", "kW"),
        ("reactive_power_kvar", "Reactive Power Q", "kVAR"),
        ("ambient_temp_c", "Site / Ambient Temp Ta", "°C"),
        ("junction_temp_c", "IGBT Junction Temp Tj", "°C"),
    ]
    targets = [
        ("derating_pct", "Derating (%)"),
        ("efficiency_pct", "Conversion Efficiency (%)"),
        ("power_loss_kw", "Power Loss (kW)"),
    ]

    effects: list[dict[str, Any]] = []
    for t_col, t_label in targets:
        if t_col not in w or w[t_col].notna().sum() < 20:
            for d_col, d_label, d_unit in drivers:
                effects.append({
                    "target": t_col,
                    "target_label": t_label,
                    "driver": d_col,
                    "driver_label": d_label,
                    "driver_unit": d_unit,
                    "supported": False,
                    "reason": f"Target `{t_col}` unavailable in this dataset.",
                })
            continue

        # Build standardized multivariate OLS coefficients across available drivers
        avail_d = [d_col for d_col, _, _ in drivers if d_col in w and w[d_col].notna().sum() >= 20]
        beta_map: dict[str, float] = {}
        if avail_d:
            sub_mv = w[avail_d + [t_col]].dropna()
            if len(sub_mv) >= 25 and float(sub_mv[t_col].std()) > 1e-9:
                X = sub_mv[avail_d].to_numpy(dtype=float)
                y = sub_mv[t_col].to_numpy(dtype=float)
                x_std = np.std(X, axis=0)
                keep = x_std > 1e-9
                if np.any(keep):
                    Xk = (X[:, keep] - np.mean(X[:, keep], axis=0)) / x_std[keep]
                    yk = (y - np.mean(y)) / max(float(np.std(y)), 1e-9)
                    coefs, *_ = np.linalg.lstsq(Xk, yk, rcond=None)
                    for col_name, b_val in zip([c for c, k in zip(avail_d, keep) if k], coefs):
                        beta_map[col_name] = round(float(b_val), 4)

        for d_col, d_label, d_unit in drivers:
            if d_col not in w or w[d_col].notna().sum() < 20:
                effects.append({
                    "target": t_col,
                    "target_label": t_label,
                    "driver": d_col,
                    "driver_label": d_label,
                    "driver_unit": d_unit,
                    "supported": False,
                    "reason": f"Required signal `{d_col}` absent in this dataset.",
                })
                continue
            pair = w[[d_col, t_col]].dropna()
            if len(pair) < 20 or float(pair[d_col].std()) <= 1e-9 or float(pair[t_col].std()) <= 1e-9:
                effects.append({
                    "target": t_col,
                    "target_label": t_label,
                    "driver": d_col,
                    "driver_label": d_label,
                    "driver_unit": d_unit,
                    "supported": False,
                    "reason": "Insufficient paired variance.",
                })
                continue
            xv = pair[d_col].to_numpy(dtype=float)
            yv = pair[t_col].to_numpy(dtype=float)
            r_val, p_val = stats.pearsonr(xv, yv)
            slope_dy_dx = float(stats.linregress(xv, yv).slope)
            beta_val = beta_map.get(d_col, round(float(r_val), 4))
            effects.append({
                "target": t_col,
                "target_label": t_label,
                "driver": d_col,
                "driver_label": d_label,
                "driver_unit": d_unit,
                "supported": True,
                "sample_count": int(len(pair)),
                "pearson_r": round(float(r_val), 4),
                "p_value": round(float(p_val), 5),
                "standardized_beta": beta_val,
                "abs_effect": round(abs(beta_val), 4),
                "marginal_sensitivity": round(slope_dy_dx, 4),
                "direction": "INCREASING" if beta_val > 0.02 else ("DECREASING" if beta_val < -0.02 else "NEUTRAL"),
                "provenance": "SIMULATED" if is_synthetic else ("DERIVED" if t_col != "ac_power_kw" else "MEASURED"),
            })

    # Pre-sorted driver impact ranking per target (sorted descending by |standardized_beta|)
    by_target: dict[str, list[dict[str, Any]]] = {}
    for t_col, _ in targets:
        rows_t = [e for e in effects if e["target"] == t_col]
        rows_t.sort(key=lambda r: (0 if r["supported"] else 1, -abs(r.get("standardized_beta") or 0.0)))
        by_target[t_col] = rows_t

    return {
        "effects": effects,
        "by_target": by_target,
        "drivers_tested": [d[0] for d in drivers],
        "method": "Standardized Multivariate OLS (beta) + Pearson r + Bivariate dY/dX Marginal Sensitivity",
        "caution": "Empirical driver effects show statistical sensitivity across operating states; physical root-cause confirmation requires controlled boundary measurements.",
    }


def compute_horizontal_rankings(
    df: pd.DataFrame,
    dataset_id: str,
    cfg: dict[str, Any] | None = None,
    dq_events_count: int = 0,
    is_synthetic: bool = False,
) -> dict[str, Any]:
    """Section 7 Horizontal Bars: Provisional Severity Ranking, Unit-Grouped Trend Slopes,
    Sorted Slope / Avg Efficiency Ranking & 4-Driver Effects.
    """
    w = _enrich_derived_columns(df, cfg=cfg)
    policy = get_threshold_policy()
    invs = sorted(w["inverter_id"].dropna().unique().tolist()) if "inverter_id" in w else ["Asset"]

    # Weights transparent & versioned (renormalized over available indicators only — never mixes unavailable with 0)
    base_weights = {"derating_norm": 0.30, "efficiency_drop_norm": 0.20, "anomaly_norm": 0.20, "dq_deficit_norm": 0.15, "thermal_norm": 0.15}
    sev_rows = []
    slope_groups: dict[str, list[dict[str, Any]]] = {"kW/day": [], "%/day": [], "°C/day": [], "kVAR/day": []}
    norm_slope_rows: list[dict[str, Any]] = []
    enriched_frames: list[pd.DataFrame] = []

    for inv in invs:
        sub = w[w["inverter_id"] == inv].copy() if "inverter_id" in w else w.copy()
        der = analyze_inverter_derating(sub, asset_config=cfg or {}, dataset_id=dataset_id, policy=policy)
        eff = compute_efficiency_analysis(sub, derating_frame=der.get("frame"), dataset_id=dataset_id, policy=policy)
        frame = der.get("frame") if der.get("frame") is not None else sub
        enriched_frames.append(frame)

        # Indicators normalized cleanly to [0, 100] screening scale
        norms: dict[str, float | None] = {
            "derating_norm": min(100.0, max(0.0, float(der.get("mean_daytime_derating_pct") or 0.0) * 2.5)) if der.get("supported") else None,
            "efficiency_drop_norm": min(100.0, max(0.0, abs(float(eff.get("efficiency_deviation_pct") or 0.0)) * 10.0)) if eff.get("supported") and (eff.get("efficiency_deviation_pct") or 0) < 0 else (0.0 if eff.get("supported") else None),
            "anomaly_norm": None,
            "dq_deficit_norm": round(min(100.0, dq_events_count * 2.5), 2),
            "thermal_norm": min(100.0, max(0.0, (float(sub["junction_temp_c"].max()) - 75.0) * 2.5)) if "junction_temp_c" in sub and sub["junction_temp_c"].notna().any() else None,
        }
        if "ac_power_kw" in sub and sub["ac_power_kw"].notna().sum() >= 10:
            v = sub["ac_power_kw"].dropna().to_numpy(dtype=float)
            med = float(np.median(v))
            mad = max(1.4826 * float(np.median(np.abs(v - med))), 1e-4)
            anom_pct = 100.0 * float(np.mean(np.abs(v - med) / mad > 3.5))
            norms["anomaly_norm"] = round(min(100.0, anom_pct * 5.0), 2)

        avail_w = {k: wt for k, wt in base_weights.items() if norms.get(k) is not None}
        w_sum = sum(avail_w.values())
        score = sum(norms[k] * (wt / w_sum) for k, wt in avail_w.items()) if w_sum > 0 else None
        missing_ind = [k for k, v in norms.items() if v is None]

        avg_eff_val = _sf(eff.get("average_efficiency_pct"), 3) if eff.get("supported") else None

        sev_rows.append({
            "inverter_id": inv,
            "provisional_severity_score": round(score, 2) if score is not None else None,
            "mean_daytime_derating_pct": der.get("mean_daytime_derating_pct"),
            "average_efficiency_pct": avg_eff_val,
            "efficiency_deviation_pct": eff.get("efficiency_deviation_pct"),
            "missing_indicators": missing_ind,
            "weight_coverage_pct": round(100.0 * w_sum, 1),
            "evidence_status": "PROVISIONAL_PARTIAL_INPUTS" if missing_ind else "PROVISIONAL_COMPLETE_INPUTS",
            "normalized_indicators": {k: round(v, 2) if v is not None else None for k, v in norms.items()},
        })

        # Elapsed-time trend slopes per inverter grouped STRICTLY by compatible physical units
        # Plus Sorted Slope / Avg Efficiency & Baseline-Normalized Slopes
        for p, grp_unit in [
            ("ac_power_kw", "kW/day"),
            ("reactive_power_kvar", "kVAR/day"),
            ("derating_pct", "%/day"),
            ("efficiency_pct", "%/day"),
            ("junction_temp_c", "°C/day"),
            ("delta_t_igbt_c", "°C/day"),
            ("ambient_temp_c", "°C/day"),
        ]:
            if p in frame and frame[p].notna().sum() >= 12 and "timestamp" in frame:
                tr = compute_elapsed_time_trend(frame["timestamp"], frame[p], param_name=p)
                if tr.get("supported"):
                    slope_val = float(tr["slope_per_day"])
                    mean_val = float(pd.to_numeric(frame[p], errors="coerce").dropna().mean())
                    norm_pct_day = round((slope_val / max(abs(mean_val), 1e-3)) * 100.0, 4)
                    slope_over_eff = round(slope_val / avg_eff_val, 6) if (avg_eff_val and avg_eff_val > 1.0) else None
                    row_sl = {
                        "inverter_id": inv,
                        "parameter": p,
                        "display_name": UNIT_MAP.get(p, (p,))[0],
                        "label": f"{inv} · {UNIT_MAP.get(p, (p,))[0]}",
                        "slope": slope_val,
                        "slope_unit": grp_unit,
                        "mean_value": round(mean_val, 3),
                        "avg_efficiency_pct": avg_eff_val,
                        "slope_over_avg_eff": slope_over_eff,
                        "normalized_slope_pct_per_day": norm_pct_day,
                        "direction": tr["trend_direction"],
                        "elapsed_days": tr["elapsed_days"],
                        "sample_count": tr["sample_count"],
                    }
                    slope_groups[grp_unit].append(row_sl)
                    norm_slope_rows.append(row_sl)

    sev_rows.sort(key=lambda r: -(r["provisional_severity_score"] or -1.0))
    norm_slope_rows.sort(
        key=lambda x: -(abs(x["slope_over_avg_eff"]) if x["slope_over_avg_eff"] is not None else abs(x["normalized_slope_pct_per_day"]))
    )

    driver_df = pd.concat(enriched_frames, ignore_index=True) if enriched_frames else w
    driver_effects = compute_driver_effects(driver_df, is_synthetic=is_synthetic)

    return {
        "severity_ranking": sev_rows,
        "severity_methodology": {
            "status": "PROVISIONAL_SCREENING_SCORE (Not Calibrated PoF)",
            "version": "v1.0.0",
            "formula": "Score = sum_{i in available}(w_i / sum_avail w_j * norm_i)",
            "base_weights": base_weights,
            "missing_data_rule": "Unavailable indicators are NEVER zero-filled; weights renormalize strictly over available indicators with coverage % displayed.",
            "provenance": "SIMULATED" if is_synthetic else "DERIVED",
        },
        "trend_slopes_by_unit": {u: sorted(rows, key=lambda x: -abs(x["slope"])) for u, rows in slope_groups.items() if rows},
        "normalized_slope_ratio_ranking": norm_slope_rows,
        "driver_effects": driver_effects,
    }


def compute_analytics_hub_bundle(
    df: pd.DataFrame,
    dataset_id: str,
    cfg: dict[str, Any] | None = None,
    resolution: str = "daily",
    parameter: str = "ac_power_kw",
    heatmap_metric: str = "ac_power_kw",
    corr_method: str = "pearson",
    dq_events_count: int = 0,
    is_synthetic: bool = False,
) -> dict[str, Any]:
    """Assemble the complete Section 1-12 multi-resolution analytics payload from verified backend data."""
    w = _enrich_derived_columns(df, cfg=cfg)
    electrical = compute_electrical_analytics(w, resolution=resolution)
    thermal = compute_expanded_thermal_analytics(w, cfg=cfg, resolution=resolution, is_synthetic=is_synthetic)
    efficiency = compute_expanded_efficiency_analytics(w, resolution=resolution, is_synthetic=is_synthetic)
    stat_param = compute_time_resolution_stats(w, parameter, resolution=resolution)
    rankings = compute_horizontal_rankings(w, dataset_id=dataset_id, cfg=cfg, dq_events_count=dq_events_count, is_synthetic=is_synthetic)
    anomalies = detect_persistent_anomalies(w, dataset_id=dataset_id, is_synthetic=is_synthetic)
    heatmaps = compute_heatmaps(
        w,
        resolution=resolution,
        heatmap_metric=heatmap_metric,
        corr_method=corr_method,
        severity_rows=rankings["severity_ranking"],
        anomaly_events=anomalies.get("events", []),
        is_synthetic=is_synthetic,
        cfg=cfg,
        dataset_id=dataset_id,
    )

    # All parameter distributions cleanly for quick tabular summary
    summary_table = [
        compute_summary_distribution(w[col], col)
        for col in [c for c in UNIT_MAP if c in w and w[c].notna().any()]
    ]

    return {
        "dataset_id": dataset_id,
        "resolution": resolution,
        "parameter": parameter,
        "provenance": "SIMULATED" if is_synthetic else "MEASURED",
        "summary_statistics_table": summary_table,
        "statistical_parameter_series": stat_param,
        "electrical": electrical,
        "thermal": thermal,
        "efficiency": efficiency,
        "rankings": rankings,
        "heatmaps": heatmaps,
        "persistent_anomalies": anomalies,
    }
