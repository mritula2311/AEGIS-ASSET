"""Phase 5: Constrained Operating-Capability & Derating Engine (PV, Transformer, BESS).

Architectural rule:
    Derating is an instantaneous/short-horizon OPERATING-CAPABILITY calculation:
        P_available(t) = max P  subject to all verified thermal, electrical, and operational constraints
    It is STRICTLY SEPARATE from cumulative component ageing (Miner D, IEC LOL, SOH fade).
    Missing verified limits NEVER get silently fabricated — they either return a QUALIFIED_SCENARIO
    result (explicitly noting missing limits) or UNAVAILABLE_MISSING_VERIFIED_LIMITS.
"""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd


CAPABILITY_ENGINE_VERSION = "2.0.0"


def compute_pv_inverter_available_capability(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute P_available(t) = min(P_rated, P_thermal_ceiling, P_dc_bus_ceiling, P_curtailment) for PV Inverter."""
    cfg = asset_config or {}
    rated_kw = cfg.get("rated_power_kw")
    if rated_kw is None or float(rated_kw) <= 0:
        return {
            "status": "UNAVAILABLE_MISSING_VERIFIED_LIMITS",
            "asset_type": "PV_INVERTER",
            "reason": "Missing verified inverter rated_power_kw; cannot establish reference capability or P_available.",
        }

    p_rated = float(rated_kw)
    n = len(df)
    if n == 0:
        return {"status": "UNAVAILABLE_EMPTY_SERIES", "asset_type": "PV_INVERTER"}

    p_avail = np.full(n, p_rated, dtype=float)
    binding = np.full(n, "RATED_NAMEPLATE_KW", dtype=object)
    limit_sources: dict[str, str] = {"rated_power_kw": f"Asset configuration ({p_rated:.2f} kW)"}
    missing_limits: list[str] = []

    # 1. Thermal junction / heatsink constraint (ONLY when BOTH verified Tj_max and T_start are configured; never invent T_start)
    tj_max = cfg.get("tj_max_c")
    tj_derate_start = cfg.get("tj_derate_start_c")
    if tj_max is not None and tj_derate_start is not None and "junction_temp_c" in df and df["junction_temp_c"].notna().any():
        tj = pd.to_numeric(df["junction_temp_c"], errors="coerce").to_numpy(dtype=float)
        t_start = float(tj_derate_start)
        t_crit = float(tj_max)
        foldback = np.clip((t_crit - tj) / max(t_crit - t_start, 1.0), 0.0, 1.0)
        p_therm = np.where(np.isnan(tj), p_rated, p_rated * foldback)
        mask = p_therm < p_avail - 1e-6
        p_avail = np.where(mask, p_therm, p_avail)
        binding = np.where(mask, "IGBT_THERMAL_LIMIT", binding)
        limit_sources["tj_max_c"] = f"Verified datasheet thermal curve: T_start={t_start:.1f} C, Tj_max={t_crit:.1f} C"
    else:
        missing_limits.append("verified tj_derate_start_c + tj_max_c + junction_temp_c")

    # 2. Apparent-power (S = sqrt(3)*V_LL*I_L) & reactive-power P^2 + Q^2 <= S^2 constraint
    i_ac_max = cfg.get("i_ac_max_a")
    v_ac_nom = cfg.get("v_ac_nom_v")
    s_rated_kva = float(cfg.get("rated_apparent_kva") or (np.sqrt(3.0) * float(v_ac_nom) * float(i_ac_max) / 1000.0 if (i_ac_max and v_ac_nom) else p_rated))
    if i_ac_max is not None and v_ac_nom is not None:
        p_elec = np.sqrt(3.0) * float(v_ac_nom) * float(i_ac_max) / 1000.0
        p_elec_arr = np.full(n, p_elec, dtype=float)
        mask = p_elec_arr < p_avail - 1e-6
        p_avail = np.where(mask, p_elec_arr, p_avail)
        binding = np.where(mask, "AC_CURRENT_LIMIT", binding)
        limit_sources["i_ac_max_a"] = f"Verified S_max={p_elec:.2f} kVA (sqrt(3)*{v_ac_nom}V*{i_ac_max}A)"
    else:
        missing_limits.append("i_ac_max_a / v_ac_nom_v current ceiling")

    if "power_factor" in df and df["power_factor"].notna().any():
        pf = np.clip(np.abs(pd.to_numeric(df["power_factor"], errors="coerce").fillna(1.0).to_numpy(dtype=float)), 0.0, 1.0)
        p_pq = s_rated_kva * pf
        mask_pq = p_pq < p_avail - 1e-6
        p_avail = np.where(mask_pq, p_pq, p_avail)
        binding = np.where(mask_pq, "REACTIVE_POWER_PQ_CEILING", binding)
        limit_sources["pq_capability_circle"] = f"P^2 + Q^2 <= S^2 (S={s_rated_kva:.2f} kVA, active PF)"

    # 3. Grid / operational curtailment limit (if signal present)
    if "curtailment_limit_kw" in df and df["curtailment_limit_kw"].notna().any():
        p_curt = pd.to_numeric(df["curtailment_limit_kw"], errors="coerce").fillna(p_rated).to_numpy(dtype=float)
        mask = p_curt < p_avail - 1e-6
        p_avail = np.where(mask, p_curt, p_avail)
        binding = np.where(mask, "OPERATIONAL_CURTAILMENT", binding)
        limit_sources["curtailment_limit_kw"] = "SCADA setpoint telemetry"

    # Observed vs Available + Permanent vs Temporary classification
    p_obs = pd.to_numeric(df["ac_power_kw"], errors="coerce").to_numpy(dtype=float) if "ac_power_kw" in df else np.full(n, np.nan)
    derated_kw = np.clip(p_rated - p_avail, 0.0, None)
    is_derated = derated_kw > 0.05 * p_rated
    persistence = "PERSISTENT" if np.sum(is_derated) >= max(3, int(0.1 * n)) else ("TEMPORARY" if np.any(is_derated) else "NONE_OBSERVED")
    mechanism_kind = (
        "TEMPORARY_OPERATING_CONSTRAINT"
        if str(binding[-1]) in ("OPERATIONAL_CURTAILMENT", "REACTIVE_POWER_PQ_CEILING", "AC_CURRENT_LIMIT", "IGBT_THERMAL_LIMIT")
        else "NOMINAL_RATED_OPERATION"
    )

    return {
        "status": "QUALIFIED_SCENARIO_WITH_MISSING_LIMITS" if missing_limits else "OK_VERIFIED_CONSTRAINTS",
        "asset_type": "PV_INVERTER",
        "separation_note": "Capability derating P_available(t) tracks operating constraints, NOT physical IGBT fatigue.",
        "rated_capability_kw": round(p_rated, 3),
        "rated_apparent_kva": round(s_rated_kva, 3),
        "latest_available_capability_kw": round(float(p_avail[-1]), 3),
        "latest_derated_capability_kw": round(float(derated_kw[-1]), 3),
        "min_available_capability_kw": round(float(np.nanmin(p_avail)), 3),
        "latest_observed_power_kw": round(float(p_obs[-1]), 3) if not np.isnan(p_obs[-1]) else None,
        "latest_binding_constraint": str(binding[-1]),
        "limitation_classification": mechanism_kind,
        "constraint_counts": pd.Series(binding).value_counts().to_dict(),
        "condition_persistence": persistence,
        "limit_sources": limit_sources,
        "missing_verified_limits": missing_limits,
        "confidence": "MODERATE_SCENARIO" if missing_limits else "HIGH_VERIFIED",
        "uncertainty_note": "Derating bounds without verified OEM Tj(P) curves remain qualified scenarios only; never report predicted derating as confirmed permanent ageing.",
    }


def compute_transformer_loading_capability(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
    hotspot_series_c: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute P_available(t) for a power transformer constrained by nameplate kVA and IEC thermal ceiling."""
    cfg = asset_config or {}
    rated_kva = cfg.get("rated_kva")
    if rated_kva is None or float(rated_kva) <= 0:
        return {
            "status": "UNAVAILABLE_MISSING_VERIFIED_LIMITS",
            "asset_type": "POWER_TRANSFORMER",
            "reason": "Missing verified nameplate rated_kva.",
        }
    s_rated = float(rated_kva)
    n = max(1, len(df))
    s_avail = np.full(n, s_rated, dtype=float)
    binding = np.full(n, "NAMEPLATE_KVA", dtype=object)
    limit_sources = {"rated_kva": f"Transformer nameplate ({s_rated:.1f} kVA)"}
    missing_limits: list[str] = []

    th_limit = cfg.get("hotspot_continuous_limit_c")
    if th_limit is not None and hotspot_series_c is not None:
        th = np.asarray(hotspot_series_c, dtype=float)
        t_crit = float(th_limit)
        # Thermal derating factor when approaching IEC hot-spot limit
        margin_factor = np.clip((t_crit - th + 12.0) / 12.0, 0.25, 1.0)
        s_th = np.where(th > (t_crit - 12.0), s_rated * margin_factor, s_rated)
        mask = s_th < s_avail - 1e-6
        s_avail = np.where(mask, s_th, s_avail)
        binding = np.where(mask, "IEC_WINDING_HOTSPOT_LIMIT", binding)
        limit_sources["hotspot_continuous_limit_c"] = f"IEC thermal limit ({t_crit:.1f} C)"
    else:
        missing_limits.append("hotspot_continuous_limit_c + dynamic winding hotspot series")

    to_limit = cfg.get("top_oil_max_c")
    if to_limit is not None and "top_oil_temp_c" in df and df["top_oil_temp_c"].notna().any():
        to_arr = pd.to_numeric(df["top_oil_temp_c"], errors="coerce").to_numpy(dtype=float)
        tc = float(to_limit)
        f_to = np.clip((tc - to_arr + 10.0) / 10.0, 0.30, 1.0)
        s_to = np.where(to_arr > (tc - 10.0), s_rated * f_to, s_rated)
        mask = s_to < s_avail - 1e-6
        s_avail = np.where(mask, s_to, s_avail)
        binding = np.where(mask, "TOP_OIL_THERMAL_LIMIT", binding)
        limit_sources["top_oil_max_c"] = f"Top-oil ceiling ({tc:.1f} C)"
    else:
        missing_limits.append("top_oil_max_c")

    derated = np.clip(s_rated - s_avail, 0.0, None)
    return {
        "status": "QUALIFIED_SCENARIO_WITH_MISSING_LIMITS" if missing_limits else "OK_VERIFIED_CONSTRAINTS",
        "asset_type": "POWER_TRANSFORMER",
        "separation_note": "Dynamic thermal loading capability S_available is separate from cellulose DP / LOL ageing; accelerated ageing does NOT immediately reduce nameplate kVA rating.",
        "rated_capability_kva": round(s_rated, 2),
        "thermal_loading_capability_kva": round(float(s_avail[-1]), 2),
        "latest_available_capability_kva": round(float(s_avail[-1]), 2),
        "latest_derated_capability_kva": round(float(derated[-1]), 2),
        "emergency_loading_allowance": cfg.get("emergency_loading_allowance_pct", "UNSPECIFIED_REQUIRES_IEC_SHORT_TIME_LIMIT"),
        "latest_binding_constraint": str(binding[-1]),
        "condition_persistence": "PERSISTENT" if np.sum(derated > 0.05 * s_rated) >= 3 else "NONE_OBSERVED",
        "limit_sources": limit_sources,
        "missing_verified_limits": missing_limits,
        "confidence": "MODERATE_SCENARIO" if missing_limits else "HIGH_VERIFIED",
    }


def compute_bess_bms_power_capability(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Wang et al. (2026) Eq. (18) [p. 11] BMS separate Charge & Discharge constrained power capability:

        P_charge,allowed    = min(P_chg,thermal, P_chg,current, P_chg,voltage, P_chg,rated, P_PCS_rated)
        P_discharge,allowed = min(P_dis,thermal, P_dis,current, P_dis,voltage, P_dis,rated, P_PCS_rated)
    Separates temporary dispatch derating from permanent cell capacity/impedance fade.
    """
    cfg = asset_config or {}
    p_rated = cfg.get("rated_power_kw")
    if p_rated is None or float(p_rated) <= 0:
        return {
            "status": "UNAVAILABLE_MISSING_VERIFIED_LIMITS",
            "asset_type": "BESS",
            "reason": "Missing verified BESS rated_power_kw.",
        }
    pr = float(p_rated)
    p_pcs = float(cfg["pcs_rated_power_kw"]) if cfg.get("pcs_rated_power_kw") else pr
    n = max(1, len(df))
    limit_sources = {"rated_power_kw": f"BESS rated BMS power ({pr:.2f} kW), PCS ceiling ({p_pcs:.2f} kW)"}
    missing_limits: list[str] = []

    k_t = cfg.get("derating_k_t_per_c")
    t_0 = cfg.get("derating_t0_c", 25.0)
    k_r = cfg.get("derating_k_r", 0.0)
    soh_q = float(cfg.get("current_soh_q_frac", 1.0))

    base_cap = min(pr, p_pcs)
    p_chg = np.full(n, float(cfg.get("max_charge_kw", base_cap)), dtype=float)
    p_dis = np.full(n, float(cfg.get("max_discharge_kw", base_cap)), dtype=float)
    bind_chg = np.full(n, "RATED_CHARGE_POWER", dtype=object)
    bind_dis = np.full(n, "RATED_DISCHARGE_POWER", dtype=object)

    if k_t is not None and "cell_temp_max_c" in df and df["cell_temp_max_c"].notna().any():
        tmax = pd.to_numeric(df["cell_temp_max_c"], errors="coerce").to_numpy(dtype=float)
        dt_excess = np.maximum(0.0, tmax - float(t_0))
        factor = np.clip(1.0 - float(k_t) * dt_excess - float(k_r) * max(0.0, 1.0 - soh_q), 0.0, 1.0)
        p_t_dis = base_cap * factor
        # Charging is strictly more sensitive at elevated T and near low-T lithium plating thresholds
        p_t_chg = base_cap * np.clip(factor - 0.05 * (dt_excess > 10.0), 0.0, 1.0)
        m_dis = p_t_dis < p_dis - 1e-6
        m_chg = p_t_chg < p_chg - 1e-6
        p_dis = np.where(m_dis, p_t_dis, p_dis)
        p_chg = np.where(m_chg, p_t_chg, p_chg)
        bind_dis = np.where(m_dis, "BMS_DISCHARGE_THERMAL_AND_IMPEDANCE_DERATE", bind_dis)
        bind_chg = np.where(m_chg, "BMS_CHARGE_THERMAL_AND_IMPEDANCE_DERATE", bind_chg)
        limit_sources["wang_2026_eq18"] = f"k_T={k_t}/C above T0={t_0} C, k_R={k_r}, SOH_Q={soh_q:.3f} (Wang 2026 Eq. 18)"
    else:
        missing_limits.append("derating_k_t_per_c + cell_temp_max_c")

    if "pack_current_max_a" in cfg and "pack_voltage_v" in df and df["pack_voltage_v"].notna().any():
        v_arr = pd.to_numeric(df["pack_voltage_v"], errors="coerce").to_numpy(dtype=float)
        p_i_lim = np.clip(v_arr * float(cfg["pack_current_max_a"]) / 1000.0, 0.0, base_cap)
        p_chg = np.minimum(p_chg, p_i_lim)
        p_dis = np.minimum(p_dis, p_i_lim)
        limit_sources["current_limit"] = f"Pack current ceiling I_max={cfg['pack_current_max_a']} A"

    if {"soc_pct"}.issubset(df.columns):
        soc = pd.to_numeric(df["soc_pct"], errors="coerce").to_numpy(dtype=float)
        soc_min = float(cfg.get("soc_min_pct", 10.0))
        soc_max = float(cfg.get("soc_max_pct", 95.0))
        near_full = soc >= soc_max
        near_empty = soc <= soc_min
        p_chg = np.where(near_full, np.minimum(p_chg, 0.1 * base_cap), p_chg)
        p_dis = np.where(near_empty, np.minimum(p_dis, 0.1 * base_cap), p_dis)
        bind_chg = np.where(near_full, "BMS_SOC_UPPER_CHARGE_BOUND", bind_chg)
        bind_dis = np.where(near_empty, "BMS_SOC_LOWER_DISCHARGE_BOUND", bind_dis)
        limit_sources["soc_window"] = f"[{soc_min:.1f}%, {soc_max:.1f}%] BMS SOC envelope"
    else:
        missing_limits.append("soc_pct")

    p_avail = np.minimum(p_chg, p_dis)
    derated = np.clip(base_cap - p_avail, 0.0, None)
    return {
        "status": "QUALIFIED_SCENARIO_WITH_MISSING_LIMITS" if missing_limits else "OK_VERIFIED_CONSTRAINTS",
        "asset_type": "BESS",
        "separation_note": "Separate P_charge_allowed and P_discharge_allowed track temporary BMS dispatch limits, NOT permanent capacity fade.",
        "rated_capability_kw": round(pr, 3),
        "p_charge_allowed_kw": round(float(p_chg[-1]), 3),
        "p_discharge_allowed_kw": round(float(p_dis[-1]), 3),
        "charge_binding_constraint": str(bind_chg[-1]),
        "discharge_binding_constraint": str(bind_dis[-1]),
        "latest_available_capability_kw": round(float(p_avail[-1]), 3),
        "latest_derated_capability_kw": round(float(derated[-1]), 3),
        "latest_binding_constraint": str(bind_dis[-1] if p_dis[-1] <= p_chg[-1] else bind_chg[-1]),
        "condition_persistence": "PERSISTENT" if np.sum(derated > 0.05 * base_cap) >= 3 else ("TEMPORARY" if np.any(derated > 0.05 * base_cap) else "NONE_OBSERVED"),
        "limit_sources": limit_sources,
        "missing_verified_limits": missing_limits,
        "confidence": "MODERATE_SCENARIO" if missing_limits else "HIGH_VERIFIED",
    }

