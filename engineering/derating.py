"""PV Inverter Derating Detection, Mechanism Discrimination, Efficiency Analysis, Thermal Impact & Forecasting Engine."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from engineering.models import (
    compute_efficiency_and_losses,
    expected_pv_power_baseline,
    extract_thermal_cycles_rainflow,
    thermal_rc_steady_state,
)
from engineering.registry import (
    DATA_REQUIREMENTS_FULL_THERMAL_VALIDATION,
    PARAMETER_METADATA_REGISTRY,
    get_threshold_policy,
)

STATUS_NOT_AVAILABLE = "NOT AVAILABLE — REQUIRED INPUT NOT PRESENT"
STATUS_MODEL_ESTIMATE = "MODEL ESTIMATE — NOT DIRECTLY MEASURED"
STATUS_SYNTHETIC_PROXY = "SYNTHETIC PROXY — DEMONSTRATION ONLY"
STATUS_MEASURED_PUBLIC = "MEASURED — PUBLIC TELEMETRY"
STATUS_DERIVED_MEASURED = "DERIVED FROM MEASURED"


def _clean_float(val: Any, digits: int = 3) -> float | None:
    try:
        v = float(val)
        return None if (np.isnan(v) or np.isinf(v)) else round(v, digits)
    except Exception:
        return None


def _is_synthetic_dataset(df: pd.DataFrame, dataset_id: str | None = None, prov_map: dict[str, str] | None = None) -> bool:
    if dataset_id and "synthetic" in dataset_id.lower():
        return True
    if "data_origin" in df and len(df) and "synthetic" in str(df["data_origin"].iloc[0]).lower():
        return True
    if prov_map and any("synthetic" in str(v).lower() for v in prov_map.values()):
        return True
    return False


def _select_expected_power_series(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Select the most defensible available expected AC power reference series."""
    cfg = asset_config or {}
    if df.empty or "ac_power_kw" not in df:
        return {
            "supported": False,
            "expected_kw": None,
            "model_name": None,
            "provenance": STATUS_NOT_AVAILABLE,
            "reason": "Measured ac_power_kw or expected-power baseline inputs are unavailable.",
        }

    # Prefer validated Hybrid Physics+ML reference when available, then RF regressor, then deterministic PV physics baseline
    if "pred_power_hybrid" in df and df["pred_power_hybrid"].notna().any():
        exp = pd.to_numeric(df["pred_power_hybrid"], errors="coerce").values
        return {
            "supported": True,
            "expected_kw": np.clip(exp, 0.0, None),
            "model_name": "Hybrid Physics + ML Residual (`hybrid_residual`)",
            "provenance": STATUS_MODEL_ESTIMATE,
            "reason": "Expected AC output derived from first-principles PV irradiance/temperature physics plus verified residual correction.",
        }
    if "pred_power_rf" in df and df["pred_power_rf"].notna().any():
        exp = pd.to_numeric(df["pred_power_rf"], errors="coerce").values
        return {
            "supported": True,
            "expected_kw": np.clip(exp, 0.0, None),
            "model_name": "Random Forest Operating Context (`rf_regressor`)",
            "provenance": STATUS_MODEL_ESTIMATE,
            "reason": "Expected AC output predicted from irradiance, ambient temperature, wind speed & cloud context.",
        }
    if "physics_baseline" in df and df["physics_baseline"].notna().any():
        exp = pd.to_numeric(df["physics_baseline"], errors="coerce").values
        return {
            "supported": True,
            "expected_kw": np.clip(exp, 0.0, None),
            "model_name": "PV Array Physics Baseline (`expected_pv_power_baseline`)",
            "provenance": STATUS_MODEL_ESTIMATE,
            "reason": "Expected AC output from POA irradiance, ambient/NOCT cell temperature & configured rack aperture.",
        }
    if {"irradiance_wm2", "ambient_temp_c"}.issubset(df.columns):
        area = None
        if "rack_area_m2" in df and df["rack_area_m2"].notna().any():
            area = pd.to_numeric(df["rack_area_m2"], errors="coerce").fillna(cfg.get("rack_area_m2") or np.nan).values
        elif cfg.get("rack_area_m2"):
            area = np.full(len(df), float(cfg["rack_area_m2"]))
        if area is not None and not np.all(np.isnan(area)):
            exp = expected_pv_power_baseline(df["irradiance_wm2"], df["ambient_temp_c"], area)
            return {
                "supported": True,
                "expected_kw": exp,
                "model_name": "PV Array Physics Baseline (`expected_pv_power_baseline`)",
                "provenance": STATUS_MODEL_ESTIMATE,
                "reason": "Deterministic POA irradiance + cell temperature PV array baseline.",
            }
    return {
        "supported": False,
        "expected_kw": None,
        "model_name": None,
        "provenance": STATUS_NOT_AVAILABLE,
        "reason": "Missing irradiance, ambient temperature, or rack aperture needed to establish expected AC output.",
    }


def _classify_mechanism_for_window(
    wdf: pd.DataFrame,
    asset_config: dict[str, Any],
    policy: dict[str, Any],
    is_synth: bool,
) -> dict[str, Any]:
    """Discriminate physical derating mechanisms using only measured/available signals."""
    cfg = asset_config or {}
    q_mean = float(wdf["cpdu_quality_q"].mean()) if "cpdu_quality_q" in wdf else 1.0
    q_min = float(policy["cpdu_qmin"]["value"])
    rated_kw = cfg.get("rated_power_kw") or (float(wdf["rated_power_kw"].dropna().iloc[0]) if "rated_power_kw" in wdf and wdf["rated_power_kw"].notna().any() else None)
    mean_pac = float(wdf["ac_power_kw"].mean()) if "ac_power_kw" in wdf else 0.0
    mean_irr = float(wdf["irradiance_wm2"].mean()) if "irradiance_wm2" in wdf else None

    if q_mean < q_min:
        return {
            "mechanism": "SENSOR_OR_DATA_QUALITY_PROBLEM",
            "status": "CONFIRMED_QUALITY_ISSUE",
            "contributors": [f"Low sensor quality Q_t={q_mean:.2f} < {q_min:.2f}"],
            "note": "Sensor missingness, spikes, or stuck channel prevents attributing power loss to inverter derating.",
        }

    if mean_irr is not None and mean_irr < 100.0:
        return {
            "mechanism": "LOW_IRRADIANCE_OR_ENVIRONMENTAL_VARIATION",
            "status": "ENVIRONMENTAL_REGIME",
            "contributors": [f"Low mean irradiance ({mean_irr:.1f} W/m²)"],
            "note": "Operating under low irradiance / cloud transient regime rather than inverter limitation.",
        }

    if rated_kw and mean_pac >= 0.97 * float(rated_kw):
        return {
            "mechanism": "INVERTER_CAPACITY_LIMITATION_OR_AC_CLIPPING",
            "status": "SUPPORTED",
            "contributors": [f"Actual AC power ({mean_pac:.2f} kW) at rated ceiling ({rated_kw:.2f} kW)"],
            "note": "Output approaches inverter nameplate capacity (AC clipping / peak power saturation).",
        }

    has_thermal = ("junction_temp_c" in wdf and wdf["junction_temp_c"].notna().any()) or ("heatsink_temp_c" in wdf and wdf["heatsink_temp_c"].notna().any())
    has_dc = "dc_power_kw" in wdf and wdf["dc_power_kw"].notna().any()
    has_grid = ("grid_frequency_hz" in wdf and wdf["grid_frequency_hz"].notna().any()) or ("ac_voltage_v" in wdf and wdf["ac_voltage_v"].notna().any())

    if has_thermal:
        tj_val = float(wdf["junction_temp_c"].mean()) if "junction_temp_c" in wdf and wdf["junction_temp_c"].notna().any() else None
        hs_val = float(wdf["heatsink_temp_c"].mean()) if "heatsink_temp_c" in wdf and wdf["heatsink_temp_c"].notna().any() else None
        amb_val = float(wdf["ambient_temp_c"].mean()) if "ambient_temp_c" in wdf and wdf["ambient_temp_c"].notna().any() else 25.0
        tj_lim = cfg.get("tj_max_c") or (float(policy["synthetic_demo_tj_limit_c"]["value"]) if is_synth else None)
        eff_val = float(wdf["efficiency_pct"].mean()) if "efficiency_pct" in wdf and wdf["efficiency_pct"].notna().any() else None
        elevated_hs = hs_val is not None and (hs_val - amb_val) > 25.0
        elevated_tj = tj_val is not None and (tj_lim is not None and tj_val >= tj_lim * 0.85 or (tj_val - amb_val) > 45.0)
        if elevated_tj or elevated_hs:
            contributors = []
            if tj_val is not None:
                contributors.append(f"Mean Tj={tj_val:.1f} °C ({'SYNTHETIC_PROXY' if is_synth else 'MEASURED'})")
            if hs_val is not None:
                contributors.append(f"Mean Heatsink={hs_val:.1f} °C (ΔT vs Amb={hs_val - amb_val:.1f} °C)")
            if eff_val is not None:
                contributors.append(f"Efficiency={eff_val:.2f}%")
            return {
                "mechanism": "THERMAL_DERATING",
                "status": "SUPPORTED_WITH_LIMITATIONS" if is_synth else "SUPPORTED",
                "contributors": contributors,
                "note": "Sustained thermal rise aligns with output reduction; causal verification requires inverter thermal-foldback flag.",
            }

    if has_grid:
        freq = float(wdf["grid_frequency_hz"].mean()) if "grid_frequency_hz" in wdf and wdf["grid_frequency_hz"].notna().any() else 50.0
        pf = float(wdf["power_factor"].mean()) if "power_factor" in wdf and wdf["power_factor"].notna().any() else 1.0
        if abs(freq - 50.0) > 0.35 or pf < 0.92:
            return {
                "mechanism": "GRID_RELATED_LIMITATION" if abs(freq - 50.0) > 0.35 else "CURTAILMENT",
                "status": "SUPPORTED_WITH_LIMITATIONS" if is_synth else "SUPPORTED",
                "contributors": [f"Grid freq={freq:.2f} Hz, PF={pf:.3f}"],
                "note": "AC grid frequency deviation or reactive power factor shift coincides with reduced active export.",
            }

    if has_dc and "expected_ac_kw" in wdf:
        dc_mean = float(wdf["dc_power_kw"].mean())
        exp_mean = float(wdf["expected_ac_kw"].mean())
        eff_mean = float(wdf["efficiency_pct"].mean()) if "efficiency_pct" in wdf and wdf["efficiency_pct"].notna().any() else None
        if dc_mean < exp_mean * 0.90 and (eff_mean is None or eff_mean > 94.0):
            return {
                "mechanism": "DC_SIDE_POWER_LIMITATION",
                "status": "SUPPORTED_WITH_LIMITATIONS" if is_synth else "SUPPORTED",
                "contributors": [f"DC input {dc_mean:.2f} kW below array expected {exp_mean:.2f} kW; efficiency stable ({eff_mean:.1f}%)"],
                "note": "Array DC input is already suppressed (soiling, string fault, or MPPT limit) while inverter conversion efficiency holds.",
            }

    if "scenario_label" in wdf and wdf["scenario_label"].notna().any():
        top_scen = str(wdf["scenario_label"].mode().iloc[0])
        if top_scen != "NORMAL":
            return {
                "mechanism": "CURTAILMENT" if "curtail" in top_scen.lower() else "UNEXPLAINED_OUTPUT_DEVIATION",
                "status": "SUPPORTED_WITH_LIMITATIONS",
                "contributors": [f"Scenario context tag: {top_scen}"],
                "note": "Observed deficit reflects synthetic operating scenario without exceeding thermal limits.",
            }

    missing_needed = []
    if not has_thermal:
        missing_needed.append("heatsink_temp_c / junction_temp_c")
    if not has_dc:
        missing_needed.append("dc_power_kw")
    if not has_grid:
        missing_needed.append("grid_frequency_hz / ac_voltage_v")
    return {
        "mechanism": "FURTHER_INVESTIGATION_REQUIRED",
        "status": "FURTHER_INVESTIGATION_REQUIRED",
        "contributors": [f"Missing discriminating telemetry: {', '.join(missing_needed) or 'SCADA curtailment flag'}"],
        "note": "AC output is below expected power, but thermal, DC, and grid-curtailment signals needed to separate root causes are absent. Do NOT label as thermal IGBT derating.",
    }


def analyze_inverter_derating(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
    provenance_map: dict[str, str] | None = None,
    dataset_id: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Calculate comparable expected vs actual AC power, derating %, power loss kW, events, and mechanisms."""
    cfg = asset_config or {}
    pol = policy or get_threshold_policy()
    is_synth = _is_synthetic_dataset(df, dataset_id=dataset_id, prov_map=provenance_map)

    if df.empty or "ac_power_kw" not in df:
        return {
            "supported": False,
            "operating_status": "Insufficient Evidence",
            "reason": "No telemetry rows or ac_power_kw channel available.",
            "events": [],
            "summary": {},
        }

    work = df.sort_values("timestamp").copy() if "timestamp" in df and df["timestamp"].notna().any() else df.copy()
    exp_info = _select_expected_power_series(work, asset_config=cfg)
    if not exp_info["supported"]:
        return {
            "supported": False,
            "operating_status": "Insufficient Evidence",
            "reason": exp_info["reason"],
            "events": [],
            "summary": {},
        }

    min_exp_kw = float(pol["min_expected_power_kw"]["value"])
    suspected_pct = float(pol["derating_suspected_pct"]["value"])
    confirmed_pct = float(pol["derating_confirmed_pct"]["value"])
    severe_pct = float(pol["derating_severe_pct"]["value"])
    min_consec = int(pol["min_consecutive_intervals"]["value"])

    actual = pd.to_numeric(work["ac_power_kw"], errors="coerce").values
    expected = exp_info["expected_kw"]
    comparable = (~np.isnan(actual)) & (~np.isnan(expected)) & (expected >= min_exp_kw)

    power_loss_kw = np.where(comparable, expected - actual, np.nan)
    raw_pct = np.divide(
        (expected - actual) * 100.0,
        expected,
        out=np.full_like(expected, np.nan, dtype=float),
        where=comparable,
    )
    derating_pct = np.clip(raw_pct, -100.0, 100.0)
    work["expected_ac_kw"] = expected
    work["power_loss_kw"] = power_loss_kw
    work["derating_pct"] = derating_pct
    work["comparable_derating"] = comparable
    work["is_derated_interval"] = comparable & (derating_pct >= suspected_pct)

    # Extract contiguous derating episodes per inverter (or single asset slice)
    events: list[dict[str, Any]] = []
    grp_iter = work.groupby("inverter_id", sort=True) if "inverter_id" in work else [("ALL", work)]
    ev_counter = 1
    for inv_id, grp in grp_iter:
        g = grp.reset_index(drop=True)
        flags = g["is_derated_interval"].values
        i = 0
        while i < len(g):
            if not flags[i]:
                i += 1
                continue
            j = i
            while j < len(g) and flags[j]:
                j += 1
            if (j - i) >= min_consec:
                w = g.iloc[i:j]
                t_start = pd.Timestamp(w["timestamp"].iloc[0]) if "timestamp" in w else None
                t_end = pd.Timestamp(w["timestamp"].iloc[-1]) if "timestamp" in w else None
                dur_min = round(max(5.0, ((t_end - t_start).total_seconds() / 60.0) + 5.0), 1) if (t_start is not None and t_end is not None) else float(len(w) * 5)
                if "timestamp" in w and len(w) > 1:
                    dt_h = w["timestamp"].diff().dt.total_seconds().fillna(300.0).clip(0, 3600.0) / 3600.0
                else:
                    dt_h = pd.Series(np.full(len(w), 5.0 / 60.0))
                energy_loss = float(np.nansum(np.clip(w["power_loss_kw"].values, 0.0, None) * dt_h.values))
                mech = _classify_mechanism_for_window(w, cfg, pol, is_synth)
                mean_d = float(np.nanmean(w["derating_pct"]))
                peak_d = float(np.nanmax(w["derating_pct"]))
                severity = "HIGH" if peak_d >= severe_pct else ("MEDIUM" if mean_d >= confirmed_pct else "LOW")
                thermal_txt = "UNAVAILABLE"
                if "junction_temp_c" in w and w["junction_temp_c"].notna().any():
                    thermal_txt = f"Tj={w['junction_temp_c'].mean():.1f}°C ({'SYNTHETIC_PROXY' if is_synth else 'MEASURED'})"
                elif "heatsink_temp_c" in w and w["heatsink_temp_c"].notna().any():
                    thermal_txt = f"Hs={w['heatsink_temp_c'].mean():.1f}°C"
                events.append(
                    {
                        "event_id": f"DER-{ev_counter:03d}",
                        "inverter_id": str(inv_id),
                        "start": str(t_start) if t_start is not None else str(i),
                        "end": str(t_end) if t_end is not None else str(j - 1),
                        "intervals": int(len(w)),
                        "duration_minutes": dur_min,
                        "mean_derating_pct": round(mean_d, 2),
                        "peak_derating_pct": round(peak_d, 2),
                        "mean_power_loss_kw": round(float(np.nanmean(np.clip(w["power_loss_kw"].values, 0.0, None))), 3),
                        "energy_loss_kwh": round(energy_loss, 2),
                        "severity": severity,
                        "thermal_status": thermal_txt,
                        "mechanism": mech["mechanism"],
                        "likely_contributors": "; ".join(mech["contributors"]),
                        "evidence": mech["status"],
                        "note": mech["note"],
                    }
                )
                ev_counter += 1
            i = j

    # Latest comparable observation summary
    comp_df = work[work["comparable_derating"]].copy()
    last_row = work.iloc[-1]
    last_comp = comp_df.iloc[-1] if not comp_df.empty else None
    active_tail = False
    active_dur_min = 0.0
    if not comp_df.empty:
        tail_flags = comp_df["is_derated_interval"].values
        k = len(tail_flags) - 1
        while k >= 0 and tail_flags[k]:
            k -= 1
        tail_cnt = len(tail_flags) - 1 - k
        if tail_cnt > 0:
            active_tail = True
            active_dur_min = float(tail_cnt * 5)

    # Determine overall operating status honestly
    q_mean = float(work["cpdu_quality_q"].mean()) if "cpdu_quality_q" in work else 1.0
    latest_derate = float(last_comp["derating_pct"]) if last_comp is not None else None
    has_thermal_risk = False
    if "junction_temp_c" in work and work["junction_temp_c"].notna().any():
        tj_lim = cfg.get("tj_max_c") or (float(pol["synthetic_demo_tj_limit_c"]["value"]) if is_synth else None)
        if tj_lim and float(work["junction_temp_c"].iloc[-1]) >= tj_lim * 0.9:
            has_thermal_risk = True

    if last_comp is None or q_mean < float(pol["cpdu_qmin"]["value"]):
        op_status = "Insufficient Evidence"
    elif has_thermal_risk and active_tail:
        op_status = "Thermal Risk"
    elif latest_derate is not None and latest_derate >= confirmed_pct and active_tail:
        op_status = "Derating Detected"
    elif (latest_derate is not None and latest_derate >= suspected_pct) or (len(events) > 0 and active_tail):
        op_status = "Derating Suspected"
    else:
        op_status = "Normal"

    total_energy_loss = round(float(sum(e["energy_loss_kwh"] for e in events)), 2)
    mech_counts: dict[str, int] = {}
    for e in events:
        mech_counts[e["mechanism"]] = mech_counts.get(e["mechanism"], 0) + 1

    return {
        "supported": True,
        "expected_power_model": exp_info["model_name"],
        "expected_power_provenance": exp_info["provenance"],
        "expected_power_reason": exp_info["reason"],
        "operating_status": op_status,
        "comparable_intervals": int(len(comp_df)),
        "total_intervals": int(len(work)),
        "latest_timestamp": str(last_row.get("timestamp", "")),
        "latest_actual_kw": _clean_float(last_row.get("ac_power_kw"), 3),
        "latest_comparable_timestamp": str(last_comp.get("timestamp", "")) if last_comp is not None else None,
        "latest_comparable_actual_kw": _clean_float(last_comp.get("ac_power_kw"), 3) if last_comp is not None else None,
        "latest_comparable_expected_kw": _clean_float(last_comp.get("expected_ac_kw"), 3) if last_comp is not None else None,
        "latest_derating_pct": _clean_float(latest_derate, 2) if latest_derate is not None else None,
        "latest_power_loss_kw": _clean_float(max(0.0, float(last_comp["power_loss_kw"])), 3) if last_comp is not None else None,
        "active_condition_duration_min": active_dur_min if active_tail else 0.0,
        "mean_daytime_derating_pct": _clean_float(comp_df["derating_pct"].clip(lower=0.0).mean(), 2) if not comp_df.empty else None,
        "event_count": len(events),
        "total_event_energy_loss_kwh": total_energy_loss,
        "mechanism_breakdown": [{"mechanism": k, "count": v} for k, v in sorted(mech_counts.items(), key=lambda x: -x[1])],
        "events": sorted(events, key=lambda e: (-e["peak_derating_pct"], -e["duration_minutes"])),
        "threshold_policy_version": pol.get("policy_version", "1.0.0"),
        "frame": work,
    }


def compute_efficiency_analysis(
    df: pd.DataFrame,
    derating_frame: pd.DataFrame | None = None,
    provenance_map: dict[str, str] | None = None,
    dataset_id: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute direct DC-to-AC conversion efficiency strictly when valid dc_power_kw and ac_power_kw exist."""
    pol = policy or get_threshold_policy()
    is_synth = _is_synthetic_dataset(df, dataset_id=dataset_id, prov_map=provenance_map)
    src_df = derating_frame if derating_frame is not None and not derating_frame.empty else df

    has_dc = "dc_power_kw" in src_df and src_df["dc_power_kw"].notna().sum() >= 5
    has_ac = "ac_power_kw" in src_df and src_df["ac_power_kw"].notna().sum() >= 5
    if not (has_dc and has_ac):
        sim = simulate_missing_inverter_telemetry(src_df, dataset_id=dataset_id) if _is_synthetic_dataset(src_df, dataset_id=dataset_id) else {}
        return {
            "supported": False,
            "status": STATUS_NOT_AVAILABLE,
            "reason": "Direct conversion efficiency requires valid measured DC input power (dc_power_kw) and AC output power (ac_power_kw). Missing DC power must NOT be substituted with irradiance.",
            "current_efficiency_pct": None,
            "reference_efficiency_pct": None,
            "efficiency_deviation_pct": None,
            "trend_direction": "UNAVAILABLE",
            "vs_load": [],
            "vs_ambient": [],
            "vs_tj": [],
            "vs_dc_vi": [],
            "during_derating": [],
            "timeseries": [],
            "simulated_preview": sim.get("efficiency_preview") if _is_synthetic_dataset(src_df, dataset_id=dataset_id) else None,
        }

    w = src_df.sort_values("timestamp").copy() if "timestamp" in src_df else src_df.copy()
    res = compute_efficiency_and_losses(w["dc_power_kw"], w["ac_power_kw"])
    w["calc_efficiency_pct"] = res["efficiency_pct"]
    w["calc_losses_kw"] = res["total_conversion_losses_kw"]
    valid = w[w["calc_efficiency_pct"].notna() & (w["dc_power_kw"] > 1.0)].copy()

    if valid.empty:
        return {
            "supported": False,
            "status": STATUS_NOT_AVAILABLE,
            "reason": "No intervals exceeded minimum DC power validity threshold (> 1.0 kW).",
        }

    # Reference baseline efficiency from high-quality non-derated normal operating intervals
    normal_mask = ~valid["is_derated_interval"] if "is_derated_interval" in valid else pd.Series(True, index=valid.index)
    ref_eff = float(valid.loc[normal_mask, "calc_efficiency_pct"].median()) if normal_mask.any() else float(valid["calc_efficiency_pct"].median())
    cur_eff = float(valid["calc_efficiency_pct"].iloc[-1])
    mean_eff = float(valid["calc_efficiency_pct"].mean())
    dev_eff = cur_eff - ref_eff

    # Linear trend over last 60 valid intervals
    tail_eff = valid["calc_efficiency_pct"].tail(60).values
    slope = float(np.polyfit(np.arange(len(tail_eff)), tail_eff, 1)[0]) if len(tail_eff) >= 6 else 0.0
    trend = "DECLINING" if slope < -0.02 else ("IMPROVING" if slope > 0.02 else "STABLE")

    # Binned summaries
    valid["load_bin"] = pd.cut(valid["ac_power_kw"], bins=5)
    vs_load = [
        {"bin": str(b), "mean_eff_pct": round(float(g["calc_efficiency_pct"].mean()), 3), "count": int(len(g))}
        for b, g in valid.groupby("load_bin", observed=True)
        if not g.empty
    ]

    vs_ambient = []
    if "ambient_temp_c" in valid:
        step = max(1, len(valid) // 300)
        vs_ambient = [
            {"ambient_temp_c": round(float(r["ambient_temp_c"]), 2), "efficiency_pct": round(float(r["calc_efficiency_pct"]), 3)}
            for _, r in valid.iloc[::step].iterrows()
            if pd.notna(r["ambient_temp_c"])
        ]

    vs_tj = []
    if "junction_temp_c" in valid and valid["junction_temp_c"].notna().any():
        step = max(1, len(valid) // 300)
        vs_tj = [
            {"junction_temp_c": round(float(r["junction_temp_c"]), 2), "efficiency_pct": round(float(r["calc_efficiency_pct"]), 3)}
            for _, r in valid.iloc[::step].iterrows()
            if pd.notna(r["junction_temp_c"])
        ]

    vs_dc_vi = []
    if {"dc_voltage_v", "dc_current_a"}.issubset(valid.columns):
        step = max(1, len(valid) // 300)
        vs_dc_vi = [
            {
                "dc_voltage_v": round(float(r["dc_voltage_v"]), 2),
                "dc_current_a": round(float(r["dc_current_a"]), 2),
                "efficiency_pct": round(float(r["calc_efficiency_pct"]), 3),
            }
            for _, r in valid.iloc[::step].iterrows()
            if pd.notna(r["dc_voltage_v"]) and pd.notna(r["dc_current_a"])
        ]

    # Before vs During vs After derating comparison
    during_cmp = []
    if "is_derated_interval" in valid:
        d_flag = valid["is_derated_interval"].values
        pre_flag = np.roll(d_flag, -3) & (~d_flag)
        post_flag = np.roll(d_flag, 3) & (~d_flag)
        for label, m in [
            ("Normal (Non-Derated)", ~d_flag),
            ("Pre-Derating Window", pre_flag),
            ("During Derating Events", d_flag),
            ("Post-Derating Recovery", post_flag),
        ]:
            if np.any(m):
                during_cmp.append(
                    {
                        "phase": label,
                        "intervals": int(np.sum(m)),
                        "mean_efficiency_pct": round(float(valid.loc[m, "calc_efficiency_pct"].mean()), 3),
                        "mean_loss_kw": round(float(valid.loc[m, "calc_losses_kw"].mean()), 3),
                    }
                )

    step_ts = max(1, len(valid) // 500)
    ts_rows = [
        {
            "timestamp": str(r["timestamp"]) if "timestamp" in r else "",
            "efficiency_pct": _clean_float(r["calc_efficiency_pct"], 3),
            "reference_efficiency_pct": round(ref_eff, 3),
            "losses_kw": _clean_float(r["calc_losses_kw"], 3),
            "ac_power_kw": _clean_float(r["ac_power_kw"], 3),
            "dc_power_kw": _clean_float(r["dc_power_kw"], 3),
            "is_derated": bool(r.get("is_derated_interval", False)),
        }
        for _, r in valid.iloc[::step_ts].iterrows()
    ]

    warn_drop = float(pol["efficiency_drop_warn_pct"]["value"])
    return {
        "supported": True,
        "status": STATUS_SYNTHETIC_PROXY if is_synth else STATUS_DERIVED_MEASURED,
        "formula": "Efficiency (%) = (AC Output Power / DC Input Power) × 100",
        "current_efficiency_pct": round(cur_eff, 2),
        "average_efficiency_pct": round(mean_eff, 2),
        "reference_efficiency_pct": round(ref_eff, 2),
        "reference_note": "Median efficiency across daytime non-derated operating intervals (P_dc > 1.0 kW).",
        "efficiency_deviation_pct": round(dev_eff, 2),
        "trend_direction": trend,
        "deterioration_alert": dev_eff <= -warn_drop,
        "boundary_note": res["boundary_note"],
        "vs_load": vs_load,
        "vs_ambient": vs_ambient,
        "vs_tj": vs_tj,
        "vs_dc_vi": vs_dc_vi,
        "during_derating": during_cmp,
        "timeseries": ts_rows,
    }


def compute_parameter_health_table(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
    provenance_map: dict[str, str] | None = None,
    dataset_id: str | None = None,
    applicability: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build Section 1 Inverter Operating Parameters table with honest provenance & unavailable markers."""
    cfg = asset_config or {}
    prov_map = provenance_map or {}
    is_synth = _is_synthetic_dataset(df, dataset_id=dataset_id, prov_map=prov_map)
    app_status = {a["model_family"]: a["applicability_status"] for a in (applicability or [])}
    last_ts = str(df["timestamp"].max()) if "timestamp" in df and len(df) else None

    rows: list[dict[str, Any]] = []
    monitored = 0
    unavailable = 0
    out_of_range = 0
    abnormal_trends = 0

    for spec in PARAMETER_METADATA_REGISTRY:
        p = spec["parameter"]
        deps = spec["model_dependencies"]
        dep_str = ", ".join(f"{m} ({app_status.get(m, 'REGISTERED')})" for m in deps)
        rng = spec.get("operating_range")
        if spec.get("operating_range_from_config"):
            cval = cfg.get(spec["operating_range_from_config"])
            rng = {"min": -20.0, "max": float(cval)} if cval else None
        elif rng and rng.get("max_from_config"):
            cval = cfg.get(rng["max_from_config"])
            rng = {"min": rng["min"], "max": float(cval)} if cval else {"min": rng["min"], "max": None}

        rng_label = "UNCONFIGURED — REQUIRES DATASHEET"
        if rng:
            lo = f"{rng['min']}" if rng.get("min") is not None else "-∞"
            hi = f"{rng['max']}" if rng.get("max") is not None else "+∞"
            rng_label = f"[{lo}, {hi}] {spec['unit']}"

        if p in df and df[p].notna().any():
            monitored += 1
            s = pd.to_numeric(df[p], errors="coerce").dropna()
            latest = float(s.iloc[-1]) if not s.empty else None
            classification = STATUS_SYNTHETIC_PROXY if is_synth else (
                STATUS_DERIVED_MEASURED if prov_map.get(p) == "DERIVED_FROM_MEASURED" else STATUS_MEASURED_PUBLIC
            )
            valid_status = "VALID"
            alert_st = "OK"
            if rng and latest is not None:
                if (rng.get("min") is not None and latest < rng["min"]) or (rng.get("max") is not None and latest > rng["max"]):
                    out_of_range += 1
                    valid_status = "OUT_OF_RANGE"
                    alert_st = "ALERT"

            # Trend direction from linear slope across recent 24 valid samples
            tail = s.tail(24).values
            trend = "STABLE"
            if len(tail) >= 8:
                std_t = float(np.std(tail))
                slope = float(np.polyfit(np.arange(len(tail)), tail, 1)[0])
                if std_t > 1e-6:
                    norm_slope = slope * len(tail) / max(std_t, 1e-6)
                    if norm_slope > 1.8:
                        trend = "RISING_ABNORMAL" if p in ("junction_temp_c", "heatsink_temp_c", "estimated_losses_kw") else "RISING"
                    elif norm_slope < -1.8:
                        trend = "FALLING_ABNORMAL" if p in ("efficiency_pct", "ac_power_kw") else "FALLING"
                if "ABNORMAL" in trend:
                    abnormal_trends += 1
                    if alert_st == "OK":
                        alert_st = "WATCH"

            rows.append({
                "parameter": p,
                "display_name": spec["display_name"],
                "latest_value": _clean_float(latest, 3),
                "unit": spec["unit"],
                "timestamp": last_ts,
                "significance": spec["significance"],
                "source_provenance": prov_map.get(p, "SYNTHETIC_PROXY" if is_synth else "MEASURED_PUBLIC"),
                "measurement_classification": classification,
                "validity_status": valid_status,
                "operating_range": rng_label,
                "trend": trend,
                "alert_status": alert_st,
                "model_dependencies": dep_str,
            })
        else:
            unavailable += 1
            rows.append({
                "parameter": p,
                "display_name": spec["display_name"],
                "latest_value": None,
                "unit": spec["unit"],
                "timestamp": None,
                "significance": spec["significance"],
                "source_provenance": "NOT_PRESENT",
                "measurement_classification": STATUS_NOT_AVAILABLE,
                "validity_status": "UNAVAILABLE",
                "operating_range": rng_label,
                "trend": "UNAVAILABLE",
                "alert_status": "MISSING_SIGNAL",
                "model_dependencies": dep_str,
            })

    return {
        "parameters": rows,
        "summary": {
            "total_catalog_parameters": len(rows),
            "monitored_parameters": monitored,
            "unavailable_parameters": unavailable,
            "outside_operating_range": out_of_range,
            "abnormal_trend_parameters": abnormal_trends,
        },
    }


def predict_derating_horizon(
    df: pd.DataFrame,
    dataset_id: str,
    asset_id: str | None = None,
) -> dict[str, Any]:
    """Chronological, leakage-free short-horizon derating & power-loss forecaster using HistGradientBoosting."""
    if df.empty or "derating_pct" not in df or "irradiance_wm2" not in df:
        return {
            "supported": False,
            "reason": "Derating baseline series or irradiance inputs unavailable for forecasting.",
        }

    work = df.sort_values("timestamp").copy() if "timestamp" in df else df.copy()
    comp = work[work["comparable_derating"] & work["derating_pct"].notna()].copy()
    if len(comp) < 80:
        return {
            "supported": False,
            "reason": f"Insufficient comparable daytime intervals ({len(comp)} < 80) for chronological validation.",
        }

    # Strict lagged features only (uses values available at t to predict t+1 horizon)
    comp["derating_lag1"] = comp["derating_pct"].shift(1)
    comp["derating_lag3"] = comp["derating_pct"].shift(3)
    comp["irr_delta"] = comp["irradiance_wm2"].diff()
    comp["amb_delta"] = comp["ambient_temp_c"].diff() if "ambient_temp_c" in comp else 0.0
    comp["target_next_derating"] = comp["derating_pct"].shift(-1)

    feat_cols = [c for c in ["irradiance_wm2", "ambient_temp_c", "wind_speed_ms", "ac_power_kw", "derating_pct", "derating_lag1", "derating_lag3", "irr_delta", "amb_delta", "heatsink_temp_c", "junction_temp_c", "dc_power_kw"] if c in comp and comp[c].notna().any()]
    clean = comp.dropna(subset=feat_cols + ["target_next_derating"]).copy()
    if len(clean) < 60:
        return {
            "supported": False,
            "reason": "Too few complete lagged daytime transitions after boundary trimming.",
        }

    split_idx = int(len(clean) * 0.75)
    X_train = clean[feat_cols].iloc[:split_idx]
    y_train = clean["target_next_derating"].iloc[:split_idx].values
    X_test = clean[feat_cols].iloc[split_idx:]
    y_test = clean["target_next_derating"].iloc[split_idx:].values

    model = HistGradientBoostingRegressor(max_iter=80, max_depth=4, random_state=42)
    model.fit(X_train, y_train)
    preds_test = np.clip(model.predict(X_test), -100.0, 100.0)
    abs_err = np.abs(y_test - preds_test)
    mae = float(np.mean(abs_err))
    q90 = float(np.percentile(abs_err, 90))
    ss_res = float(np.sum((y_test - preds_test) ** 2))
    ss_tot = float(np.sum((y_test - np.mean(y_test)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-6 else 0.0

    latest_x = clean[feat_cols].iloc[[-1]]
    next_pred = float(np.clip(model.predict(latest_x)[0], -100.0, 100.0))
    latest_exp = float(clean["expected_ac_kw"].iloc[-1])
    pred_loss_kw = max(0.0, latest_exp * (next_pred / 100.0))

    # Top influencing parameters by absolute correlation with next-step derating on validation set
    drivers = []
    for c in feat_cols:
        if c == "derating_pct":
            continue
        corr = clean[c].corr(clean["target_next_derating"])
        if pd.notna(corr):
            drivers.append({
                "parameter": c,
                "correlation": round(float(corr), 3),
                "abs_correlation": round(abs(float(corr)), 3),
                "latest_value": _clean_float(clean[c].iloc[-1], 3),
            })
    drivers.sort(key=lambda d: -d["abs_correlation"])

    # Recent predicted vs observed trace for chart 9
    tail_test = clean.iloc[split_idx:].tail(200).copy()
    tail_preds = np.clip(model.predict(tail_test[feat_cols]), -100.0, 100.0)
    trace = [
        {
            "timestamp": str(tail_test["timestamp"].iloc[k]) if "timestamp" in tail_test else str(k),
            "observed_derating_pct": _clean_float(tail_test["target_next_derating"].iloc[k], 2),
            "predicted_derating_pct": _clean_float(tail_preds[k], 2),
            "ci_low": _clean_float(tail_preds[k] - q90, 2),
            "ci_high": _clean_float(tail_preds[k] + q90, 2),
        }
        for k in range(len(tail_test))
    ]

    return {
        "supported": True,
        "model_id": f"{dataset_id}__derating_horizon_histgb",
        "model_version": "v1.0.0",
        "prediction_horizon": "Next comparable 5-min daytime interval (t + 1 step)",
        "predicted_derating_pct": round(next_pred, 2),
        "predicted_power_loss_kw": round(pred_loss_kw, 3),
        "prediction_interval_90_pct": [round(next_pred - q90, 2), round(next_pred + q90, 2)],
        "uncertainty_half_width_pct": round(q90, 2),
        "chronological_mae_pct": round(mae, 2),
        "chronological_r2": round(r2, 3),
        "validation_protocol": f"Chronological 75/25 forward holdout ({len(X_train)} train / {len(X_test)} test comparable daytime intervals; {asset_id or 'Fleet'})",
        "provenance": STATUS_SYNTHETIC_PROXY if _is_synthetic_dataset(df, dataset_id) else STATUS_MODEL_ESTIMATE,
        "applicable_conditions": "Comparable daytime irradiance regime (expected AC >= min_expected_power_kw).",
        "limitations": (
            "Short-horizon autoregressive predictor conditioned on meteorological & AC operating history; "
            "cannot anticipate manual grid curtailment commands or unmeasured internal thermal faults without thermal telemetry."
        ),
        "top_influencing_features": drivers[:8],
        "predicted_vs_observed_trace": trace,
    }


def compute_thermal_impact_analysis(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
    derating_res: dict[str, Any] | None = None,
    dataset_id: str | None = None,
    policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build thermal parameter registry, 10 IGBT relationship datasets, headroom & correlation vs causation guard."""
    cfg = asset_config or {}
    pol = policy or get_threshold_policy()
    is_synth = _is_synthetic_dataset(df, dataset_id=dataset_id)
    has_tj = "junction_temp_c" in df and df["junction_temp_c"].notna().any()
    has_hs = "heatsink_temp_c" in df and df["heatsink_temp_c"].notna().any()
    has_loss = "estimated_losses_kw" in df and df["estimated_losses_kw"].notna().any()
    tj_limit = cfg.get("tj_max_c") or (float(pol["synthetic_demo_tj_limit_c"]["value"]) if (is_synth and has_tj) else None)
    tj_limit_source = (
        "Configured Asset Datasheet (AssetConfiguration.tj_max_c)"
        if cfg.get("tj_max_c")
        else ("SYNTHETIC_PROXY Benchmark Policy Threshold (Demo Only)" if (is_synth and has_tj) else "UNCONFIGURED — NO OEM T_j,max LIMIT SPECIFIED")
    )

    thermal_params = []
    for p_name, label, unit in [
        ("junction_temp_c", "IGBT Junction Temperature", "°C"),
        ("heatsink_temp_c", "Heatsink Temperature", "°C"),
        ("ambient_temp_c", "Ambient Temperature", "°C"),
        ("estimated_losses_kw", "Estimated Losses", "kW"),
        ("dc_current_a", "DC Input Current", "A"),
        ("switching_frequency_hz", "Switching Frequency", "Hz"),
        ("cooling_condition", "Cooling Condition", "Status"),
    ]:
        present = p_name in df and df[p_name].notna().any()
        thermal_params.append({
            "parameter": p_name,
            "display_name": label,
            "unit": unit,
            "latest_value": _clean_float(df[p_name].dropna().iloc[-1], 3) if present else None,
            "status": (STATUS_SYNTHETIC_PROXY if is_synth else STATUS_MEASURED_PUBLIC) if present else STATUS_NOT_AVAILABLE,
            "provenance": "SYNTHETIC_PROXY" if (present and is_synth) else ("MEASURED_PUBLIC" if present else "ABSENT"),
        })

    # Add configured thermal resistance row honestly
    thermal_params.append({
        "parameter": "rth_jc_c_per_kw",
        "display_name": "Thermal Resistance R_th(j-c)",
        "unit": "°C/kW",
        "latest_value": cfg.get("rth_jc_c_per_kw"),
        "status": "CONFIGURED_DATASHEET" if cfg.get("rth_jc_c_per_kw") else STATUS_NOT_AVAILABLE,
        "provenance": "AssetConfiguration" if cfg.get("rth_jc_c_per_kw") else "ABSENT",
    })

    # Correlations & impact assessment (only where variables exist!)
    correlations: list[dict[str, Any]] = []
    impact_findings: list[str] = []
    src = derating_res.get("frame") if derating_res and derating_res.get("frame") is not None else df
    if has_tj:
        for other, label in [
            ("efficiency_pct", "Efficiency (%)"),
            ("ac_power_kw", "AC Power (kW)"),
            ("derating_pct", "Derating (%)"),
            ("estimated_losses_kw", "Losses (kW)"),
            ("dc_current_a", "DC Current (A)"),
            ("heatsink_temp_c", "Heatsink (°C)"),
        ]:
            if other in src and src[other].notna().sum() >= 10:
                cval = src["junction_temp_c"].corr(src[other])
                if pd.notna(cval):
                    correlations.append({"pair": f"Tj vs {label}", "pearson_r": round(float(cval), 3)})

        tj_latest = float(df["junction_temp_c"].dropna().iloc[-1])
        tj_peak = float(df["junction_temp_c"].dropna().max())
        headroom_latest = (float(tj_limit) - tj_latest) if tj_limit is not None else None
        impact_findings.append(
            f"{'[SYNTHETIC_PROXY] ' if is_synth else ''}Latest Tj={tj_latest:.1f} °C (peak={tj_peak:.1f} °C); "
            + (f"headroom={headroom_latest:.1f} °C vs {tj_limit:.1f} °C limit ({tj_limit_source})." if headroom_latest is not None else "headroom uncomputed (no T_j,max configured).")
        )
        impact_findings.append(
            "Correlation vs Causation Boundary: Positive correlation between Tj and power/losses reflects normal ohmic/switching heating under high irradiance; "
            "thermal derating causation requires efficiency drop OR AC ceiling reduction concurrent with elevated Tj above foldback onset."
        )
    else:
        impact_findings.append(
            "MODEL_NOT_APPLICABLE: Internal IGBT junction temperature and heatsink sensors are absent in this dataset. "
            "Thermal headroom and IGBT derating causation cannot be assessed without adding heatsink/case telemetry and R_th(j-c) parameters."
        )

    # Downsampled multi-axis scatter / time series for all 10 IGBT charts
    step = max(1, len(src) // 350)
    scatter_cols = [c for c in ["timestamp", "inverter_id", "ambient_temp_c", "heatsink_temp_c", "junction_temp_c", "pred_tj_hybrid", "tj_physics_c", "ac_power_kw", "dc_current_a", "estimated_losses_kw", "efficiency_pct", "derating_pct", "is_derated_interval"] if c in src.columns]
    sample = src.iloc[::step][scatter_cols].copy()
    if tj_limit is not None and "junction_temp_c" in sample:
        sample["thermal_headroom_c"] = float(tj_limit) - sample["junction_temp_c"]
    series_rows = []
    for _, r in sample.iterrows():
        item = {col: (_clean_float(r[col], 3) if col not in ("timestamp", "inverter_id", "is_derated_interval") else (bool(r[col]) if col == "is_derated_interval" else str(r[col]))) for col in sample.columns}
        series_rows.append(item)

    return {
        "junction_temp_supported": bool(has_tj),
        "heatsink_temp_supported": bool(has_hs),
        "losses_supported": bool(has_loss),
        "is_synthetic_proxy": bool(is_synth),
        "tj_limit_c": tj_limit,
        "tj_limit_source": tj_limit_source,
        "thermal_parameters": thermal_params,
        "correlations": correlations,
        "impact_findings": impact_findings,
        "data_requirements": DATA_REQUIREMENTS_FULL_THERMAL_VALIDATION,
        "series": series_rows,
        "simulated_preview": (
            simulate_missing_inverter_telemetry(src, asset_config=cfg, dataset_id=dataset_id).get("thermal_preview")
            if (not has_tj and is_synth)
            else None
        ),
    }


def simulate_missing_inverter_telemetry(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
    dataset_id: str | None = None,
) -> dict[str, Any]:
    """Generate a deterministic, physics-grounded simulation fallback ONLY for absent telemetry channels.

    Every value produced here is strictly tagged SIMULATED_FALLBACK and separated from measured fields.
    """
    if df.empty or "ac_power_kw" not in df:
        return {"supported": False, "signals": {}, "efficiency_preview": None, "thermal_preview": None, "frame": df}

    cfg = asset_config or {}
    w = df.sort_values("timestamp").copy() if "timestamp" in df and df["timestamp"].notna().any() else df.copy()
    rng = np.random.default_rng(42)
    pac = np.clip(pd.to_numeric(w["ac_power_kw"], errors="coerce").fillna(0.0).values, 0.0, None)
    irr = np.clip(pd.to_numeric(w.get("irradiance_wm2", pd.Series(np.zeros(len(w)))), errors="coerce").fillna(0.0).values, 0.0, 1400.0)
    ta = pd.to_numeric(w.get("ambient_temp_c", pd.Series(np.full(len(w), 25.0))), errors="coerce").fillna(25.0).values

    p_rated = float(cfg.get("rated_power_kw") or max(15.0, float(np.nanpercentile(pac, 99)) if np.any(pac > 0) else 20.0))
    load_frac = np.clip(pac / max(p_rated, 1.0), 0.0, 1.2)
    active = pac > 0.2

    # Simulated part-load + thermal inverter efficiency curve (%)
    sim_eff = np.where(
        active,
        np.clip(97.5 - 3.6 * np.exp(-load_frac / 0.12) - 0.035 * np.maximum(0.0, ta - 25.0) - 0.45 * np.maximum(0.0, load_frac - 0.85) + rng.normal(0.0, 0.12, len(pac)), 86.0, 98.8),
        np.nan,
    )
    sim_pdc = np.divide(pac, sim_eff / 100.0, out=np.zeros_like(pac, dtype=float), where=active & (~np.isnan(sim_eff)))
    sim_vdc = np.where(active, np.clip(585.0 + 42.0 * (irr / 1000.0) - 0.35 * (ta - 25.0) + rng.normal(0.0, 2.0, len(pac)), 420.0, 820.0), 0.0)
    sim_idc = np.divide(sim_pdc * 1000.0, sim_vdc, out=np.zeros_like(sim_pdc, dtype=float), where=active & (sim_vdc > 10.0))
    sim_vac = np.where(active, 400.0 + rng.normal(0.0, 1.8, len(pac)), 400.0)
    sim_pf = np.where(active, np.clip(0.996 - 0.015 * (1.0 - load_frac), 0.94, 1.0), 1.0)
    sim_iac = np.where(active, (pac * 1000.0) / (np.sqrt(3.0) * sim_vac * sim_pf), 0.0)
    sim_losses = np.clip(sim_pdc - pac, 0.0, None)
    sim_hs = ta + 0.012 * irr + 2.6 * sim_losses + rng.normal(0.0, 0.25, len(pac))
    sim_tj = sim_hs + 1.5 + 3.4 * sim_losses + rng.normal(0.0, 0.35, len(pac))
    tj_lim = float(cfg.get("tj_max_c") or 115.0)
    sim_headroom = tj_lim - sim_tj

    w["sim_dc_power_kw"] = sim_pdc
    w["sim_dc_voltage_v"] = sim_vdc
    w["sim_dc_current_a"] = sim_idc
    w["sim_ac_voltage_v"] = sim_vac
    w["sim_ac_current_a"] = sim_iac
    w["sim_power_factor"] = sim_pf
    w["sim_efficiency_pct"] = sim_eff
    w["sim_losses_kw"] = sim_losses
    w["sim_heatsink_temp_c"] = sim_hs
    w["sim_junction_temp_c"] = sim_tj
    w["sim_thermal_headroom_c"] = sim_headroom
    w["sim_switching_frequency_hz"] = 16000.0
    w["sim_cooling_condition"] = np.where(sim_hs > 55.0, 92.0, 75.0)

    valid = w[w["sim_efficiency_pct"].notna()].copy()
    ref_eff = float(valid["sim_efficiency_pct"].median()) if not valid.empty else 96.8
    cur_eff = float(valid["sim_efficiency_pct"].iloc[-1]) if not valid.empty else 96.5
    avg_eff = float(valid["sim_efficiency_pct"].mean()) if not valid.empty else 96.6
    dev_eff = cur_eff - ref_eff
    tail_eff = valid["sim_efficiency_pct"].tail(40).values if len(valid) >= 6 else np.array([])
    eff_slope = float(np.polyfit(np.arange(len(tail_eff)), tail_eff, 1)[0]) if len(tail_eff) >= 6 else 0.0
    eff_trend = "DECLINING" if eff_slope < -0.02 else ("IMPROVING" if eff_slope > 0.02 else "STABLE")

    step = max(1, len(w) // 400)
    s_df = w.iloc[::step]
    eff_ts = [
        {
            "timestamp": str(r.get("timestamp", "")),
            "efficiency_pct": _clean_float(r["sim_efficiency_pct"], 2),
            "reference_efficiency_pct": round(ref_eff, 2),
            "losses_kw": _clean_float(r["sim_losses_kw"], 3),
            "ac_power_kw": _clean_float(r["ac_power_kw"], 3),
            "dc_power_kw": _clean_float(r["sim_dc_power_kw"], 3),
            "simulated": True,
        }
        for _, r in s_df.iterrows()
        if pd.notna(r["sim_efficiency_pct"])
    ]
    vs_load = []
    if not valid.empty:
        valid["lb"] = pd.cut(valid["ac_power_kw"], bins=5)
        vs_load = [{"bin": str(b), "mean_eff_pct": round(float(g["sim_efficiency_pct"].mean()), 2), "count": int(len(g))} for b, g in valid.groupby("lb", observed=True) if not g.empty]

    vs_ambient = [{"ambient_temp_c": _clean_float(r["ambient_temp_c"], 2), "efficiency_pct": _clean_float(r["sim_efficiency_pct"], 2)} for _, r in s_df.iterrows() if pd.notna(r.get("sim_efficiency_pct"))]
    vs_tj = [{"junction_temp_c": _clean_float(r["sim_junction_temp_c"], 2), "efficiency_pct": _clean_float(r["sim_efficiency_pct"], 2)} for _, r in s_df.iterrows() if pd.notna(r.get("sim_efficiency_pct"))]
    during_der = []
    if "is_derated_interval" in valid:
        d_f = valid["is_derated_interval"].values
        for lbl, m in [("Normal (Non-Derated)", ~d_f), ("During Derating Events", d_f)]:
            if np.any(m):
                during_der.append({"phase": lbl, "intervals": int(np.sum(m)), "mean_efficiency_pct": round(float(valid.loc[m, "sim_efficiency_pct"].mean()), 2), "mean_loss_kw": round(float(valid.loc[m, "sim_losses_kw"].mean()), 3)})

    cyc = extract_thermal_cycles_rainflow(sim_tj[:3000])
    therm_ts = [
        {
            "timestamp": str(r.get("timestamp", "")),
            "ambient_temp_c": _clean_float(r.get("ambient_temp_c"), 2),
            "heatsink_temp_c": _clean_float(r["sim_heatsink_temp_c"], 2),
            "junction_temp_c": _clean_float(r["sim_junction_temp_c"], 2),
            "thermal_headroom_c": _clean_float(r["sim_thermal_headroom_c"], 2),
            "estimated_losses_kw": _clean_float(r["sim_losses_kw"], 3),
            "ac_power_kw": _clean_float(r["ac_power_kw"], 3),
            "dc_current_a": _clean_float(r["sim_dc_current_a"], 2),
            "efficiency_pct": _clean_float(r["sim_efficiency_pct"], 2),
            "derating_pct": _clean_float(r.get("derating_pct"), 2),
            "simulated": True,
        }
        for _, r in s_df.iterrows()
    ]

    tj_tail = sim_tj[-24:] if len(sim_tj) >= 6 else sim_tj
    tj_slope = float(np.polyfit(np.arange(len(tj_tail)), tj_tail, 1)[0]) if len(tj_tail) >= 6 else 0.0
    tj_trend = "RISING" if tj_slope > 0.15 else ("COOLING" if tj_slope < -0.15 else "STABLE")

    return {
        "supported": True,
        "provenance_tag": "SIMULATED FALLBACK — INPUTS ABSENT IN DATASET",
        "signals": {
            "dc_power_kw": _clean_float(sim_pdc[-1], 3),
            "dc_voltage_v": _clean_float(sim_vdc[-1], 2),
            "dc_current_a": _clean_float(sim_idc[-1], 2),
            "ac_voltage_v": _clean_float(sim_vac[-1], 2),
            "ac_current_a": _clean_float(sim_iac[-1], 2),
            "power_factor": _clean_float(sim_pf[-1], 3),
            "efficiency_pct": round(cur_eff, 2),
            "estimated_losses_kw": _clean_float(sim_losses[-1], 3),
            "heatsink_temp_c": _clean_float(sim_hs[-1], 2),
            "junction_temp_c": _clean_float(sim_tj[-1], 2),
            "switching_frequency_hz": 16000.0,
            "cooling_condition": _clean_float(w["sim_cooling_condition"].iloc[-1], 1),
        },
        "efficiency_preview": {
            "simulated": True,
            "status": "SIMULATED FALLBACK — DC POWER ABSENT",
            "formula": "Simulated P_dc = P_ac / eta_curve(load, Ta) — Demonstration Preview Only",
            "current_efficiency_pct": round(cur_eff, 2),
            "average_efficiency_pct": round(avg_eff, 2),
            "reference_efficiency_pct": round(ref_eff, 2),
            "efficiency_deviation_pct": round(dev_eff, 2),
            "trend_direction": eff_trend,
            "timeseries": eff_ts,
            "vs_load": vs_load,
            "vs_ambient": vs_ambient,
            "vs_tj": vs_tj,
            "during_derating": during_der,
        },
        "thermal_preview": {
            "simulated": True,
            "status": "SIMULATED FALLBACK — THERMAL RC & LOSS MODEL",
            "formula": "Simulated Tj = Ta + 0.012*G + 6.0*P_loss_sim + 1.5 (Ref Limit 115 °C)",
            "latest_tj_c": _clean_float(sim_tj[-1], 2),
            "latest_heatsink_c": _clean_float(sim_hs[-1], 2),
            "tj_limit_c": tj_lim,
            "thermal_headroom_c": _clean_float(sim_headroom[-1], 2),
            "trend": tj_trend,
            "rainflow_cycles": cyc.head(250).to_dict(orient="records") if not cyc.empty else [],
            "series": therm_ts,
        },
    }
