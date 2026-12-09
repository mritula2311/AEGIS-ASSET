"""Deterministic BESS Electro-Thermal, ECM/EKF, SOH, Chemistry-Specific Ageing & RUL Engine.

Grounded strictly in the audited BESS literature:
- Ledro et al. (2026), Measurement: Energy 10:100091 (NMC partial-discharge SOH_Q, 1-RC EKF, PF RUL with SOH_EOL)
- Wang et al. (2026), Computation 14:47 (2-RC ECM, 2R/2C thermal core/shell, capability P_max(z,T,SOH_Q))
- Terkes et al. (2026), Sci. Rep. 16:34049 (Coupled calendar/cycle decay, SLB vs FB SOH_EOL awareness)
- Khoufi et al. (2026), Sci. Rep. 16:24985 (strict cell-holdout anti-leakage safeguard)

Strict domain invariants:
1. Chemistry isolation: NMC coefficients cannot be applied silently to LFP/LTO/NCA without evidence.
2. Component isolation: Electrochemical cell/module/pack/system ageing is NEVER combined with PCS IGBT ageing.
3. Warranty separation: Engineering SOH_EOL is never presented as a universal manufacturer warranty limit.
"""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from engineering.eol_registry import EOL_ELIGIBLE, NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT


# Verified OCV curve table at 25 C for Wang et al. (2026) NMC SLB (3.1 V - 4.2 V range [p. 7])
DEFAULT_NMC_OCV_SOC = np.array([0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
DEFAULT_NMC_OCV_V = np.array([3.10, 3.45, 3.58, 3.64, 3.69, 3.74, 3.81, 3.89, 3.98, 4.08, 4.20])


def bess_coulomb_counting_partial_soh(
    df: pd.DataFrame,
    nominal_capacity_ah: float | None,
    max_crate: float = 0.5,
    min_delta_soc_pct: float = 3.0,
) -> dict[str, Any]:
    """Ledro et al. (2026) Eqs. (8)-(9) [p. 4] partial-discharge Coulomb-counting SOH_Q estimator."""
    required = {"pack_current_a", "soc_pct", "timestamp"}
    if not nominal_capacity_ah or nominal_capacity_ah <= 0 or not required.issubset(df.columns):
        return {
            "status": "BLOCKED_MISSING_PARAMETERS",
            "soh_segments": [],
            "latest_soh_q_pct": None,
            "reason": "Requires nominal_capacity_ah and (pack_current_a, soc_pct, timestamp) telemetry.",
        }

    d = df.sort_values("timestamp").reset_index(drop=True)
    ts = pd.to_datetime(d["timestamp"], errors="coerce")
    dt_s = ts.diff().dt.total_seconds().fillna(0.0).clip(lower=0.0, upper=3600.0).to_numpy(dtype=float)
    cur = pd.to_numeric(d["pack_current_a"], errors="coerce").to_numpy(dtype=float)
    soc = pd.to_numeric(d["soc_pct"], errors="coerce").to_numpy(dtype=float)

    # Identify contiguous discharge segments (I > 0 convention for discharge) within max_crate
    i_lim = float(nominal_capacity_ah) * float(max_crate)
    segments: list[dict[str, float]] = []
    in_seg = False
    start_idx = 0
    for i in range(len(d)):
        valid_dis = (not np.isnan(cur[i])) and (cur[i] > 0.02 * nominal_capacity_ah) and (abs(cur[i]) <= i_lim)
        if valid_dis and not in_seg:
            in_seg = True
            start_idx = i
        elif (not valid_dis or i == len(d) - 1) and in_seg:
            end_idx = i if valid_dis else i - 1
            if end_idx > start_idx:
                c_ah = float(np.sum(cur[start_idx + 1 : end_idx + 1] * dt_s[start_idx + 1 : end_idx + 1]) / 3600.0)
                dsoc = abs(float(soc[start_idx]) - float(soc[end_idx]))
                if dsoc >= min_delta_soc_pct and c_ah > 0:
                    soh_pct = (c_ah / float(nominal_capacity_ah)) * (100.0 / dsoc) * 100.0
                    # Ledro Eq. 9: C_k / C_N * (100 / |dSOC|) -> yields % when dSOC is in % and *100? Wait:
                    # Check units carefully! Ledro Eq. 9 prints: SOH_k = (C_k / C_N) * (100 / |SOC_end - SOC_init|),
                    # when SOC is in [0, 100] and SOH_k is fraction -> *100 gives %.
                    # Wait: if C_N = 64 Ah, dSOC = 50% (0.50), full C_k = 32 Ah -> (32/64)*(100/50) = 1.0 (fraction) -> *100 = 100%!
                    # Yes! (c_ah / C_N) * (100.0 / dsoc) is fractional SOH [0..1+]; multiply by 100 for %.
                    if 40.0 <= soh_pct <= 115.0:
                        segments.append(
                            {
                                "segment_end_idx": int(end_idx),
                                "delta_soc_pct": round(dsoc, 2),
                                "discharged_ah": round(c_ah, 3),
                                "soh_q_pct": round(soh_pct, 2),
                            }
                        )
            in_seg = False

    if not segments:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "soh_segments": [],
            "latest_soh_q_pct": None,
            "reason": f"No contiguous discharge segments with C-rate <= {max_crate}C and ΔSOC >= {min_delta_soc_pct}%.",
        }
    vals = [s["soh_q_pct"] for s in segments]
    return {
        "status": "OK",
        "method": "Ledro et al. (2026) Partial-Discharge Coulomb Counting (Eqs. 8-9)",
        "segment_count": len(segments),
        "soh_segments": segments,
        "latest_soh_q_pct": round(float(np.median(vals[-min(5, len(vals)):])), 2),
        "mean_soh_q_pct": round(float(np.mean(vals)), 2),
    }


def bess_2rc_ecm_ekf_soc(
    current_a: pd.Series | np.ndarray,
    voltage_v: pd.Series | np.ndarray,
    dt_s: pd.Series | np.ndarray | float,
    ecm_params: dict[str, Any] | None = None,
    chemistry: str | None = None,
    init_soc: float = 0.5,
) -> dict[str, Any]:
    """Wang et al. (2026) 2-RC ECM + EKF SOC & voltage residual estimator [Eqs. 4-7, 14].

    Strictly verifies chemistry match before using 2-RC / OCV parameters.
    """
    required = {"r0_ohm", "r1_ohm", "c1_f", "r2_ohm", "c2_f", "nominal_capacity_ah", "soh_q_frac", "chemistry"}
    params = dict(ecm_params or {})
    if chemistry:
        params.setdefault("chemistry", chemistry)
    missing = sorted([k for k in required if params.get(k) is None])
    if missing:
        return {
            "status": "BLOCKED_MISSING_PARAMETERS",
            "soc_est_frac": None,
            "voltage_rmse_v": None,
            "missing_parameters": missing,
            "reason": f"2-RC ECM / EKF requires chemistry-verified parameters: {missing}.",
        }
    param_chem = str(params["chemistry"]).upper()
    if chemistry and param_chem != str(chemistry).upper():
        return {
            "status": "BLOCKED_CHEMISTRY_MISMATCH",
            "soc_est_frac": None,
            "reason": f"Chemistry mismatch: asset is `{chemistry}` but ECM parameters are `{param_chem}`.",
        }
    if "ocv_soc" not in params and "NMC" not in param_chem:
        return {
            "status": "BLOCKED_MISSING_OCV_CURVE",
            "soc_est_frac": None,
            "reason": f"Non-NMC chemistry `{param_chem}` requires an explicit OCV-SOC lookup table.",
        }

    ocv_soc = np.asarray(params.get("ocv_soc", DEFAULT_NMC_OCV_SOC), dtype=float)
    ocv_v = np.asarray(params.get("ocv_v", DEFAULT_NMC_OCV_V), dtype=float)
    n_series = int(params.get("series_cells", 1))
    r0 = float(params["r0_ohm"]) * n_series
    r1 = float(params["r1_ohm"]) * n_series
    c1 = max(float(params["c1_f"]) / n_series, 1e-3)
    r2 = float(params["r2_ohm"]) * n_series
    c2 = max(float(params["c2_f"]) / n_series, 1e-3)
    q_eff = max(float(params["nominal_capacity_ah"]) * float(params["soh_q_frac"]), 1e-3)
    eta_chg = float(params.get("eta_chg", 0.995))

    i_arr = np.asarray(current_a, dtype=float)
    v_meas = np.asarray(voltage_v, dtype=float)
    dt_arr = np.full(len(i_arr), float(dt_s), dtype=float) if np.isscalar(dt_s) else np.asarray(dt_s, dtype=float)

    # Hidden state x = [soc, u1, u2]
    x = np.array([float(np.clip(init_soc, 0.0, 1.0)), 0.0, 0.0], dtype=float)
    P = np.diag([1e-2, 1e-4, 1e-4])
    Q_proc = np.diag([1e-6, 1e-7, 1e-7])
    R_meas = (0.01 * n_series) ** 2

    soc_est = np.zeros(len(i_arr), dtype=float)
    v_pred = np.zeros(len(i_arr), dtype=float)
    for k in range(len(i_arr)):
        dtk = max(0.0, float(dt_arr[k]))
        ik = float(i_arr[k])
        eta = 1.0 if ik >= 0.0 else eta_chg
        a1 = float(np.exp(-dtk / max(r1 * c1, 1e-6)))
        a2 = float(np.exp(-dtk / max(r2 * c2, 1e-6)))

        F = np.diag([1.0, a1, a2])
        x_pred = np.array(
            [
                np.clip(x[0] - (eta * ik * dtk) / (3600.0 * q_eff), 0.0, 1.0),
                a1 * x[1] + r1 * (1.0 - a1) * ik,
                a2 * x[2] + r2 * (1.0 - a2) * ik,
            ],
            dtype=float,
        )
        P_pred = F @ P @ F.T + Q_proc

        # Cell-level OCV + numerical derivative dOCV/dSOC
        z_clip = float(np.clip(x_pred[0], 0.0, 1.0))
        u_oc = float(np.interp(z_clip, ocv_soc, ocv_v)) * n_series
        eps = 1e-3
        docv_dz = ((float(np.interp(min(1.0, z_clip + eps), ocv_soc, ocv_v)) - float(np.interp(max(0.0, z_clip - eps), ocv_soc, ocv_v))) / (2.0 * eps)) * n_series
        H = np.array([[docv_dz, -1.0, -1.0]])
        y_hat = u_oc - ik * r0 - x_pred[1] - x_pred[2]
        v_pred[k] = y_hat

        innov = float(v_meas[k]) - y_hat
        S = float((H @ P_pred @ H.T)[0, 0] + R_meas)
        K = (P_pred @ H.T)[:, 0] / max(S, 1e-9)
        x = x_pred + K * innov
        x[0] = float(np.clip(x[0], 0.0, 1.0))
        P = (np.eye(3) - np.outer(K, H)) @ P_pred
        soc_est[k] = x[0]

    v_err = v_meas - v_pred
    return {
        "status": "OK",
        "chemistry": param_chem,
        "soc_est_pct": soc_est * 100.0,
        "v_pred_v": v_pred,
        "voltage_rmse_mv": round(float(np.sqrt(np.nanmean(v_err ** 2)) * 1000.0), 2),
        "latest_soc_pct": round(float(soc_est[-1] * 100.0), 2) if len(soc_est) else None,
        "equation": "Wang et al. (2026) 2-RC ECM + EKF Eqs. (4)-(7), (14)",
    }


def bess_resistance_health_and_imbalance(df: pd.DataFrame) -> dict[str, Any]:
    """Compute resistance-step SOH_R estimate & pack voltage/thermal imbalance indicators."""
    out: dict[str, Any] = {"status": "OK"}
    if "cell_voltage_spread_mv" in df and df["cell_voltage_spread_mv"].notna().any():
        sp = pd.to_numeric(df["cell_voltage_spread_mv"], errors="coerce").dropna()
        out["max_cell_voltage_spread_mv"] = round(float(sp.max()), 2)
        out["mean_cell_voltage_spread_mv"] = round(float(sp.mean()), 2)
    else:
        out["max_cell_voltage_spread_mv"] = None

    if {"cell_temp_max_c", "cell_temp_min_c"}.issubset(df.columns):
        dt = (pd.to_numeric(df["cell_temp_max_c"], errors="coerce") - pd.to_numeric(df["cell_temp_min_c"], errors="coerce")).dropna()
        out["max_cell_temp_gradient_c"] = round(float(dt.max()), 2) if not dt.empty else None
        out["peak_cell_temp_c"] = round(float(pd.to_numeric(df["cell_temp_max_c"], errors="coerce").max()), 2)
    else:
        out["max_cell_temp_gradient_c"] = None

    if {"pack_voltage_v", "pack_current_a"}.issubset(df.columns):
        dv = pd.to_numeric(df["pack_voltage_v"], errors="coerce").diff()
        di = pd.to_numeric(df["pack_current_a"], errors="coerce").diff()
        step_mask = di.abs() > 5.0
        if step_mask.sum() >= 3:
            r_eff = np.median(np.abs(dv[step_mask] / di[step_mask]))
            out["estimated_dc_r_eff_ohm"] = round(float(r_eff), 5)
        else:
            out["estimated_dc_r_eff_ohm"] = None
    return out


def bess_chemistry_ageing_and_rul(
    soh_history_pct: list[float] | np.ndarray,
    time_days: list[float] | np.ndarray,
    chemistry: str | None,
    soh_eol_pct: float | None,
    mean_temp_c: float | None = None,
    component_level: str = "BESS_SYSTEM",
    n_particles: int = 500,
    seed: int = 42,
) -> dict[str, Any]:
    """Scenario & Particle-Filter (Ledro 2026 Eqs. 22-25) capacity-fade RUL for a specific chemistry.

    Strictly returns NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT if chemistry, soh_eol_pct, or >=3 valid
    SOH points spanning meaningful degradation are absent. Never transfers coefficients across chemistries
    and never merges cell/pack ageing with PCS converter ageing.
    """
    if component_level.upper() == "PCS_CONVERTER":
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "reason": "PCS converter RUL is power-electronics reliability (IGBT/capacitor) and MUST NOT be computed from cell SOH.",
        }
    if not chemistry or soh_eol_pct is None or len(soh_history_pct) < 4 or len(time_days) < 4:
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "rul_days_median": None,
            "rul_years_median": None,
            "reason": "Insufficient SOH trajectory (>=4 points), missing chemistry verification, or missing SOH_EOL cutoff.",
        }

    y = np.asarray(soh_history_pct, dtype=float)
    t = np.asarray(time_days, dtype=float)
    span_days = float(np.max(t) - np.min(t))
    if span_days <= 5.0:
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "rul_days_median": None,
            "reason": f"Observation window ({span_days:.1f} days) too short to establish defensible fade trend.",
        }

    # Fit linear slope initial prior a_hat (% SOH / day) & intercept b_hat
    slope, intercept = np.polyfit(t, y, 1)
    # Require negative fade trend; zero or positive apparent SOH trend cannot project finite RUL responsibly
    if slope >= -1e-4:
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "observed_slope_pct_per_day": round(float(slope), 6),
            "reason": (
                "Observed SOH slope is non-decreasing (likely temperature/regime confounding, cf. Ledro 2026 p. 8-9). "
                "Abstaining rather than extrapolating spurious infinite/negative RUL."
            ),
        }

    # Bootstrap / Particle likelihood weighting (Ledro 2026 Eqs. 22-25 Table 5)
    rng = np.random.default_rng(seed)
    sigma_m = 0.5  # % SOH per Ledro Table 5
    a_samples = rng.normal(slope, max(abs(slope) * 0.25, 0.002), size=n_particles)
    b_samples = rng.normal(intercept, 0.5, size=n_particles)
    # Likelihood over trajectory
    preds = np.outer(a_samples, t) + b_samples[:, None]
    ll = -0.5 * np.mean(((y[None, :] - preds) / sigma_m) ** 2, axis=1)
    ll -= np.max(ll)
    w = np.exp(ll)
    w /= np.sum(w)

    idx = rng.choice(n_particles, size=n_particles, replace=True, p=w)
    a_post = np.minimum(a_samples[idx], -1e-4)
    b_post = b_samples[idx]

    t_now = float(np.max(t))
    t_eol_draws = (float(soh_eol_pct) - b_post) / a_post
    rul_days = np.maximum(0.0, t_eol_draws - t_now)
    rul_yrs = rul_days / 365.25
    return {
        "status": EOL_ELIGIBLE,
        "component_level": component_level,
        "chemistry": chemistry,
        "soh_eol_threshold_pct": float(soh_eol_pct),
        "current_soh_pct": round(float(y[-1]), 2),
        "fade_rate_pct_per_year": round(float(-np.median(a_post) * 365.25), 3),
        "rul_days_median": round(float(np.median(rul_days)), 1),
        "rul_years_median": round(float(np.median(rul_yrs)), 2),
        "rul_years_pi90": [round(float(np.percentile(rul_yrs, 5)), 2), round(float(np.percentile(rul_yrs, 95)), 2)],
        "eol_crossing_prob_5yr": round(float(np.mean(rul_yrs <= 5.0)), 3),
        "eol_crossing_prob_10yr": round(float(np.mean(rul_yrs <= 10.0)), 3),
        "mean_operating_temp_c": round(float(mean_temp_c), 2) if mean_temp_c is not None else None,
        "assumed_future_mission_profile": "Continuation of observed capacity-fade rate under stationary cycling/ambient stress",
        "pcs_ageing_separate": True,
        "warranty_notice": f"Engineering SOH_EOL={soh_eol_pct}% is a technical cutoff, NOT a universal manufacturer warranty limit.",
    }
