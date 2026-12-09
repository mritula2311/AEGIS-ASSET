"""Deterministic Power Transformer Thermal, Insulation Ageing, DGA & RUL Engine.

Grounded strictly in the audited transformer literature & IEC standards:
- IEC 60076-7 (2018) dynamic top-oil and winding hot-spot equations:
  Ramirez et al. (2025), Eng. Appl. Artif. Intell. 139, Eqs. (1)-(4), (34)-(37), Table 1 [p. 3, 5-7]
- IEC 60076-7 (2018) Arrhenius cellulose loss-of-life (absolute Kelvin!):
  Achour et al. (2026), Adv. Model. Simul. Eng. Sci. 13:9, Eqs. (12)-(14) [p. 13-15]
- Surrogate oil-temperature limitation check:
  Liu et al. (2026), Energy Informatics 9:25 [p. 12-13] (ETTh2 oil temp alone has no EOL ground truth)
"""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from engineering.eol_registry import EOL_ELIGIBLE, NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT


TRANSFORMER_STANDARD_EDITION = "IEC 60076-7:2018"


def iec60076_7_dynamic_thermal(
    ambient_temp_c: pd.Series | np.ndarray,
    load_factor_pu: pd.Series | np.ndarray,
    dt_min: float = 5.0,
    transformer_params: dict[str, Any] | None = None,
    measured_top_oil_temp_c: pd.Series | np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute dynamic top-oil & winding hot-spot temperature per IEC 60076-7 (2018).

    Equations (Ramirez et al. 2025 Eqs. 1-4 [p. 3]; IEC 60076-7 differential form):
        DeltaTheta_H(t) = DeltaTheta_H1(t) - DeltaTheta_H2(t)
        d(DeltaTheta_H1)/dt = (k21 * DeltaTheta_H,R * K(t)^y - DeltaTheta_H1) / (k22 * tau_w)
        d(DeltaTheta_H2)/dt = ((k21 - 1) * DeltaTheta_H,R * K(t)^y - DeltaTheta_H2) * k22 / tau_o
        Theta_H(t) = Theta_TO(t) + DeltaTheta_H(t)
    Strictly blocks unless required heat-run parameters (k21, k22, tau_o_min, tau_w_min,
    delta_theta_hr_c, y_winding_exp, cooling_mode) are provided.
    """
    required = {"delta_theta_hr_c", "k21", "k22", "tau_o_min", "tau_w_min", "y_winding_exp", "cooling_mode"}
    params = transformer_params or {}
    missing = sorted([k for k in required if params.get(k) is None])
    if measured_top_oil_temp_c is None and params.get("delta_theta_or_c") is None:
        missing.append("delta_theta_or_c_or_measured_top_oil_temp_c")
    if missing:
        return {
            "status": "BLOCKED_MISSING_PARAMETERS",
            "top_oil_temp_c": None,
            "hotspot_temp_c": None,
            "missing_parameters": missing,
            "reason": (
                f"IEC 60076-7 dynamic thermal calculation blocked; missing parameters: {missing}. "
                "AEGIS never fabricates transformer heat-run constants."
            ),
        }

    ta = np.asarray(ambient_temp_c, dtype=float)
    k_load = np.clip(np.asarray(load_factor_pu, dtype=float), 0.0, 2.5)
    dthr = float(params["delta_theta_hr_c"])
    k21 = float(params["k21"])
    k22 = float(params["k22"])
    tau_o = max(float(params["tau_o_min"]), 0.1)
    tau_w = max(float(params["tau_w_min"]), 0.1)
    y_exp = float(params["y_winding_exp"])
    cooling_mode = str(params["cooling_mode"])

    # If top-oil temperature is not measured, integrate IEC 60076-7 differential top-oil model
    if measured_top_oil_temp_c is not None:
        theta_to = np.asarray(measured_top_oil_temp_c, dtype=float)
        to_source = "MEASURED_TOP_OIL"
    else:
        dtor = float(params["delta_theta_or_c"])
        r_ratio = float(params.get("loss_ratio_r", 5.0))
        x_exp = float(params.get("x_oil_exp", 0.8))
        k11 = float(params.get("k11", 0.5))
        theta_to = np.zeros_like(k_load, dtype=float)
        theta_to[0] = ta[0] + dtor * (((1.0 + r_ratio * (k_load[0] ** 2)) / (1.0 + r_ratio)) ** x_exp)
        n_sub = max(1, int(np.ceil(dt_min / 0.5)))
        h_o = dt_min / n_sub
        alpha_o = min(1.0, h_o / (k11 * tau_o))
        for i in range(1, len(k_load)):
            cur = theta_to[i - 1]
            ss = ta[i] + dtor * (((1.0 + r_ratio * (k_load[i] ** 2)) / (1.0 + r_ratio)) ** x_exp)
            for _ in range(n_sub):
                cur = cur + alpha_o * (ss - cur)
            theta_to[i] = cur
        to_source = "IEC_60076_7_MODELED_TOP_OIL"

    # Initial steady-state hot-spot gradient (Ramirez 2025 Eq. 4 [p. 3])
    dh1 = np.zeros_like(k_load, dtype=float)
    dh2 = np.zeros_like(k_load, dtype=float)
    dh1[0] = k21 * dthr * (k_load[0] ** y_exp)
    dh2[0] = (k21 - 1.0) * dthr * (k_load[0] ** y_exp)

    n_sub_w = max(1, int(np.ceil(dt_min / max(0.25 * tau_w, 0.25))))
    h_w = dt_min / n_sub_w
    ups1 = min(1.0, h_w / (k22 * tau_w))
    ups2 = min(1.0, k22 * h_w / tau_o)

    for i in range(1, len(k_load)):
        c1, c2 = dh1[i - 1], dh2[i - 1]
        ky = k_load[i] ** y_exp
        for _ in range(n_sub_w):
            c1 = c1 + ups1 * (k21 * dthr * ky - c1)
            c2 = c2 + ups2 * ((k21 - 1.0) * dthr * ky - c2)
        dh1[i], dh2[i] = c1, c2

    delta_h = dh1 - dh2
    theta_h = theta_to + delta_h
    return {
        "status": "OK",
        "standard_edition": TRANSFORMER_STANDARD_EDITION,
        "cooling_mode": cooling_mode,
        "top_oil_source": to_source,
        "top_oil_temp_c": theta_to,
        "delta_hotspot_c": delta_h,
        "hotspot_temp_c": theta_h,
        "max_hotspot_c": round(float(np.nanmax(theta_h)), 2),
        "mean_hotspot_c": round(float(np.nanmean(theta_h)), 2),
        "exponents": {"y_winding": y_exp, "k21": k21, "k22": k22},
        "time_constants_min": {"tau_o": tau_o, "tau_w": tau_w},
    }


def iec60076_7_insulation_ageing(
    hotspot_temp_c: pd.Series | np.ndarray,
    dt_hours: float,
    insulation_type: str = "THERMALLY_UPGRADED",
) -> dict[str, Any]:
    """Compute relative ageing rate V(T_H) and integrated Loss-of-Life (LOL) in absolute Kelvin.

    - THERMALLY_UPGRADED (Achour 2026 Eq. 12 [p. 14], IEC 60076-7):
        V(T_H) = exp(15000 / (110 + 273.15) - 15000 / (T_H + 273.15))
    - NON_THERMALLY_UPGRADED (Ramirez 2025 Eq. 34 [p. 5], Montsinger IEC 60076-7):
        V(T_H) = 2 ** ((T_H - 98.0) / 6.0)
    """
    th_c = np.asarray(hotspot_temp_c, dtype=float)
    th_k = th_c + 273.15  # Mandatory absolute Kelvin conversion for Arrhenius
    if np.any(th_k <= 150.0):
        raise ValueError("Invalid physical hot-spot temperature (< -123.15 C).")

    ins = insulation_type.upper().strip()
    if ins == "THERMALLY_UPGRADED":
        t_ref_k = 110.0 + 273.15
        v_rate = np.exp((15000.0 / t_ref_k) - (15000.0 / th_k))
        law = "IEC 60076-7 Arrhenius (T_ref=110 C / 383.15 K, Ea/R=15000 K)"
    elif ins == "NON_THERMALLY_UPGRADED":
        # Equivalent Kelvin difference (T_K - 371.15) / 6.0
        v_rate = np.power(2.0, (th_k - (98.0 + 273.15)) / 6.0)
        law = "IEC 60076-7 Montsinger (T_ref=98 C / 371.15 K, doubling=6 K)"
    else:
        raise ValueError(f"Unsupported insulation_type: {insulation_type}")

    equiv_ageing_hours = float(np.nansum(v_rate) * dt_hours)
    obs_hours = float(len(th_c) * dt_hours)
    return {
        "status": "OK",
        "insulation_type": ins,
        "ageing_law": law,
        "relative_ageing_rate": v_rate,
        "mean_ageing_rate": round(float(np.nanmean(v_rate)), 4),
        "max_ageing_rate": round(float(np.nanmax(v_rate)), 4),
        "equivalent_ageing_hours": round(equiv_ageing_hours, 4),
        "observation_hours": round(obs_hours, 4),
        "acceleration_factor": round(equiv_ageing_hours / max(obs_hours, 1e-6), 4),
    }


def transformer_dga_and_oil_indicators(
    df: pd.DataFrame,
    oil_type: str | None = None,
) -> dict[str, Any]:
    """Assess oil & DGA indicators if dissolved gas / moisture measurements exist; otherwise abstain."""
    dga_cols = [c for c in ["dga_h2_ppm", "dga_c2h2_ppm", "dga_ch4_ppm", "dga_c2h4_ppm", "dga_co_ppm", "oil_moisture_ppm"] if c in df and df[c].notna().any()]
    if not dga_cols:
        return {
            "status": "INSUFFICIENT_EVIDENCE",
            "available_oil_indicators": [],
            "reason": "No dissolved gas analysis (DGA) or oil moisture measurements present in telemetry.",
        }
    latest = {c: round(float(df[c].dropna().iloc[-1]), 2) for c in dga_cols}
    alerts = []
    if latest.get("dga_c2h2_ppm", 0.0) > 1.0:
        alerts.append("Acetylene (C2H2 > 1 ppm) indicates possible arcing — check IEEE C57.104 DGA screening.")
    if latest.get("dga_h2_ppm", 0.0) > 100.0:
        alerts.append("Hydrogen (H2 > 100 ppm) above baseline screening level.")
    if latest.get("oil_moisture_ppm", 0.0) > 30.0:
        alerts.append("Elevated oil moisture (>30 ppm) accelerates cellulose paper hydrolysis.")
    return {
        "status": "OK",
        "oil_type": oil_type or "UNSPECIFIED_OIL_TYPE",
        "available_oil_indicators": dga_cols,
        "latest_values": latest,
        "screening_alerts": alerts,
    }


def estimate_transformer_insulation_rul(
    ageing_res: dict[str, Any] | None,
    has_load_factor: bool,
    t_paperlife_hours: float | None = None,
    initial_lol_hours: float | None = None,
    future_ageing_rate_scenario: float | None = None,
) -> dict[str, Any]:
    """Scenario-based transformer cellulose insulation RUL.

    Strict scientific rule: CANNOT estimate insulation RUL from oil-temperature forecasting alone.
    Requires: hotspot-based ageing rate, rated paper life (e.g. 175200 h = 20 yr or 262800 h = 30 yr),
    load-factor basis, and initial consumed life state.
    """
    if (
        not ageing_res
        or ageing_res.get("status") != "OK"
        or not has_load_factor
        or t_paperlife_hours is None
        or initial_lol_hours is None
    ):
        missing = []
        if not has_load_factor:
            missing.append("load_factor_pu")
        if not ageing_res or ageing_res.get("status") != "OK":
            missing.append("calibrated_hotspot_ageing_rate")
        if t_paperlife_hours is None:
            missing.append("t_paperlife_hours")
        if initial_lol_hours is None:
            missing.append("initial_lol_hours (prior insulation ageing state / DP)")
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "rul_years_median": None,
            "reason": (
                "Cannot claim cellulose insulation RUL from oil temperature alone. "
                f"Missing required evidence: {missing}."
            ),
        }

    total_consumed_h = float(initial_lol_hours) + float(ageing_res["equivalent_ageing_hours"])
    remaining_lol_h = max(0.0, float(t_paperlife_hours) - total_consumed_h)
    rate_scenario = float(future_ageing_rate_scenario if future_ageing_rate_scenario is not None else ageing_res["acceleration_factor"])
    rate_low = max(1e-4, rate_scenario * 0.75)
    rate_nom = max(1e-4, rate_scenario)
    rate_high = max(1e-4, rate_scenario * 1.25)

    rul_nom_yr = (remaining_lol_h / rate_nom) / 8760.0
    rul_lo_yr = (remaining_lol_h / rate_high) / 8760.0
    rul_hi_yr = (remaining_lol_h / rate_low) / 8760.0
    return {
        "status": EOL_ELIGIBLE,
        "criterion_id": "EOL-TRF-INS-001",
        "remaining_paper_life_hours": round(remaining_lol_h, 1),
        "rul_years_median": round(rul_nom_yr, 2),
        "rul_pi_years": [round(rul_lo_yr, 2), round(rul_hi_yr, 2)],
        "eol_crossing_prob_10yr": 1.0 if rul_hi_yr <= 10.0 else (0.0 if rul_lo_yr > 10.0 else 0.5),
        "assumed_future_mission_profile": f"Constant scenario relative ageing multiplier V={rate_nom:.3f} (±25% band)",
    }

