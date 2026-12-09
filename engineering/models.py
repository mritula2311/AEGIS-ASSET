"""Versioned deterministic engineering models, Rainflow counting, uncertainty analysis, and AEGMO applicability registry."""
from __future__ import annotations

from typing import Any, Callable
import numpy as np
import pandas as pd

ENGINEERING_LIB_VERSION = "1.0.0"


# -------------------- 1. Deterministic Electrical & PV Calculations --------------------

def compute_dc_power(dc_voltage_v: pd.Series | np.ndarray, dc_current_a: pd.Series | np.ndarray) -> np.ndarray:
    """Compute DC input power in kW: P_dc = V_dc * I_dc / 1000."""
    v = np.asarray(dc_voltage_v, dtype=float)
    i = np.asarray(dc_current_a, dtype=float)
    if np.any(v < -1e-3) or np.any(i < -1.0):
        raise ValueError("Physical boundary violation: DC voltage or current significantly negative.")
    return np.clip(v * i / 1000.0, 0.0, None)


def compute_ac_power_from_vi(
    ac_voltage_v: pd.Series | np.ndarray,
    ac_current_a: pd.Series | np.ndarray,
    power_factor: pd.Series | np.ndarray | float = 1.0,
    three_phase: bool = True,
) -> np.ndarray:
    """Compute AC active power in kW from line voltage, current, and power factor."""
    v = np.asarray(ac_voltage_v, dtype=float)
    i = np.asarray(ac_current_a, dtype=float)
    pf = np.asarray(power_factor, dtype=float)
    scale = np.sqrt(3.0) if three_phase else 1.0
    return np.clip(scale * v * i * np.clip(pf, -1.0, 1.0) / 1000.0, 0.0, None)


def compute_efficiency_and_losses(
    dc_power_kw: pd.Series | np.ndarray,
    ac_power_kw: pd.Series | np.ndarray,
) -> dict[str, Any]:
    """Compute conversion efficiency and total inverter losses.

    Important boundary: total conversion losses (P_dc - P_ac) include magnetics, auxiliaries,
    and wiring; they must NOT be assumed equal to IGBT semiconductor losses alone.
    """
    pdc = np.asarray(dc_power_kw, dtype=float)
    pac = np.asarray(ac_power_kw, dtype=float)
    losses = np.clip(pdc - pac, 0.0, None)
    ratio = np.divide(100.0 * pac, pdc, out=np.full_like(pdc, np.nan, dtype=float), where=pdc > 0.2)
    eff = np.where(pdc > 0.2, np.clip(ratio, 0.0, 105.0), np.nan)
    return {
        "total_conversion_losses_kw": losses,
        "efficiency_pct": eff,
        "igbt_losses_kw": None,
        "boundary_note": (
            "Total inverter conversion loss (P_dc - P_ac) is NOT equal to semiconductor IGBT loss; "
            "switch-level conduction/switching loss separation requires device datasheet parameters."
        ),
    }


def expected_pv_power_baseline(
    irradiance_wm2: pd.Series | np.ndarray,
    ambient_temp_c: pd.Series | np.ndarray,
    rack_area_m2: pd.Series | np.ndarray,
    nominal_array_eff: float = 0.165,
    temp_coeff_per_c: float = -0.004,
    noct_c: float = 45.0,
) -> np.ndarray:
    """First-principles PV array AC output baseline (kW) with cell temperature derating."""
    g = np.clip(np.asarray(irradiance_wm2, dtype=float), 0.0, 1400.0)
    ta = np.asarray(ambient_temp_c, dtype=float)
    area = np.asarray(rack_area_m2, dtype=float)
    t_cell = ta + ((noct_c - 20.0) / 800.0) * g
    derate = np.clip(1.0 + temp_coeff_per_c * (t_cell - 25.0), 0.55, 1.15)
    p_kw = (g / 1000.0) * area * nominal_array_eff * derate * 0.96
    return np.clip(p_kw, 0.0, None)


# -------------------- 2. Thermal RC Modeling --------------------

def thermal_rc_steady_state(
    p_loss_kw: pd.Series | np.ndarray,
    heatsink_temp_c: pd.Series | np.ndarray | None = None,
    ambient_temp_c: pd.Series | np.ndarray | None = None,
    irradiance_wm2: pd.Series | np.ndarray | None = None,
    rth_jc_c_per_kw: float | None = None,
    rth_ca_c_per_kw: float | None = None,
    allow_uncalibrated_demo: bool = False,
) -> dict[str, Any]:
    """Steady-state thermal RC junction-temperature model.

    Blocked unless datasheet thermal resistance parameters are supplied OR allow_uncalibrated_demo=True.
    """
    losses = np.clip(np.asarray(p_loss_kw, dtype=float), 0.0, None)
    if rth_jc_c_per_kw is None and not allow_uncalibrated_demo:
        return {
            "status": "BLOCKED_MISSING_PARAMETERS",
            "tj_c": None,
            "calibrated": False,
            "reason": "Missing calibrated IGBT junction-to-case thermal resistance R_th(j-c).",
        }

    r_jc = float(rth_jc_c_per_kw) if rth_jc_c_per_kw is not None else 3.2
    r_ca = float(rth_ca_c_per_kw) if rth_ca_c_per_kw is not None else 5.5
    calibrated = rth_jc_c_per_kw is not None

    if heatsink_temp_c is not None and not np.all(np.isnan(heatsink_temp_c)):
        tc = np.asarray(heatsink_temp_c, dtype=float)
        tj = tc + (1.5 if not calibrated else 0.0) + losses * r_jc
        boundary_used = "measured_heatsink"
    elif ambient_temp_c is not None:
        ta = np.asarray(ambient_temp_c, dtype=float)
        irr = np.asarray(irradiance_wm2, dtype=float) if irradiance_wm2 is not None else np.zeros_like(ta)
        tj = ta + 0.015 * np.nan_to_num(irr, nan=0.0) + losses * (r_jc + r_ca)
        boundary_used = "ambient_plus_irradiance"
    else:
        return {
            "status": "BLOCKED_MISSING_BOUNDARY_TEMP",
            "tj_c": None,
            "calibrated": calibrated,
            "reason": "Neither heatsink_temp_c nor ambient_temp_c is available.",
        }

    return {
        "status": "OK" if calibrated else "UNCALIBRATED_DEMO_BASELINE",
        "tj_c": tj,
        "calibrated": calibrated,
        "boundary_used": boundary_used,
        "parameters": {"rth_jc_c_per_kw": r_jc, "rth_ca_c_per_kw": r_ca},
    }


def thermal_rc_dynamic(
    p_loss_kw: np.ndarray,
    ambient_temp_c: np.ndarray,
    dt_seconds: float,
    rth_ja_c_per_kw: float,
    cth_kj_per_c: float,
    t0_c: float | None = None,
) -> np.ndarray:
    """First-order dynamic RC thermal network: C_th * dT/dt = P_loss - (T - T_a) / R_th."""
    if rth_ja_c_per_kw <= 0 or cth_kj_per_c <= 0 or dt_seconds <= 0:
        raise ValueError("Thermal RC constants and dt_seconds must be positive.")
    tau = rth_ja_c_per_kw * cth_kj_per_c
    alpha = 1.0 - np.exp(-dt_seconds / tau)
    t = np.zeros(len(p_loss_kw), dtype=float)
    t[0] = float(t0_c if t0_c is not None else ambient_temp_c[0])
    for k in range(1, len(p_loss_kw)):
        t_inf = float(ambient_temp_c[k]) + float(p_loss_kw[k]) * rth_ja_c_per_kw
        t[k] = t[k - 1] + alpha * (t_inf - t[k - 1])
    return t


# -------------------- 3. Rainflow Cycle Counting & Gated Fatigue --------------------

def _extract_turning_points(series: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Filter a 1D signal down to local extrema (peaks and valleys)."""
    s = np.asarray(series, dtype=float)
    s = s[~np.isnan(s)]
    if len(s) < 3:
        return s, np.arange(len(s))
    idx = [0]
    for i in range(1, len(s) - 1):
        d_prev = s[i] - s[i - 1]
        d_next = s[i + 1] - s[i]
        if (d_prev >= 0 and d_next < 0) or (d_prev <= 0 and d_next > 0) or (d_prev > 0 and d_next <= 0) or (d_prev < 0 and d_next >= 0):
            if s[i] != s[idx[-1]]:
                idx.append(i)
    if len(s) - 1 != idx[-1]:
        idx.append(len(s) - 1)
    idx_arr = np.asarray(idx, dtype=int)
    return s[idx_arr], idx_arr


def extract_thermal_cycles_rainflow(temp_series: pd.Series | np.ndarray) -> pd.DataFrame:
    """ASTM E1049-85 Rainflow cycle counting on a temperature time series."""
    pts, _ = _extract_turning_points(np.asarray(temp_series, dtype=float))
    if len(pts) < 2:
        return pd.DataFrame(columns=["range_c", "amplitude_c", "mean_c", "count"])

    stack: list[float] = []
    cycles: list[dict[str, float]] = []

    for x in pts:
        stack.append(float(x))
        while len(stack) >= 3:
            x0, x1, x2 = stack[-3], stack[-2], stack[-1]
            r1 = abs(x1 - x0)
            r2 = abs(x2 - x1)
            if r2 < r1:
                break
            if len(stack) == 3:
                cycles.append(
                    {"range_c": r1, "amplitude_c": r1 / 2.0, "mean_c": (x0 + x1) / 2.0, "count": 0.5}
                )
                stack.pop(0)
            else:
                cycles.append(
                    {"range_c": r1, "amplitude_c": r1 / 2.0, "mean_c": (x0 + x1) / 2.0, "count": 1.0}
                )
                stack.pop(-2)
                stack.pop(-2)

    for i in range(len(stack) - 1):
        rng = abs(stack[i + 1] - stack[i])
        cycles.append(
            {"range_c": rng, "amplitude_c": rng / 2.0, "mean_c": (stack[i] + stack[i + 1]) / 2.0, "count": 0.5}
        )

    df_cyc = pd.DataFrame(cycles)
    return df_cyc[df_cyc["range_c"] > 1e-6].reset_index(drop=True) if not df_cyc.empty else df_cyc


def compute_igbt_fatigue(
    cycles_df: pd.DataFrame,
    fatigue_curve_params: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute Miner's cumulative fatigue damage ONLY if validated Coffin-Manson/Bayerer parameters exist."""
    if fatigue_curve_params is None:
        return {
            "status": "BLOCKED_MISSING_FATIGUE_CURVE",
            "cumulative_damage": None,
            "rul_years": None,
            "reason": (
                "Component-specific validated IGBT fatigue curve parameters (A, beta1, Ea) are absent. "
                "RUL and absolute damage cannot be computed without manufacturer reliability parameters."
            ),
        }
    required = {"A", "beta1", "Ea_ev"}
    if not required.issubset(fatigue_curve_params.keys()):
        return {
            "status": "BLOCKED_INCOMPLETE_FATIGUE_PARAMS",
            "cumulative_damage": None,
            "rul_years": None,
            "reason": f"Missing required fatigue parameters: {sorted(required - set(fatigue_curve_params.keys()))}",
        }
    if cycles_df.empty:
        return {"status": "OK", "cumulative_damage": 0.0, "rul_years": None, "cycle_count": 0}

    kb_ev = 8.617333262e-5
    a_coef = float(fatigue_curve_params["A"])
    beta1 = float(fatigue_curve_params["beta1"])
    ea = float(fatigue_curve_params["Ea_ev"])
    dt = np.maximum(cycles_df["range_c"].values, 0.5)
    t_mean_k = cycles_df["mean_c"].values + 273.15
    nf = a_coef * (dt ** beta1) * np.exp(ea / (kb_ev * t_mean_k))
    damage = float(np.sum(cycles_df["count"].values / np.maximum(nf, 1.0)))
    return {
        "status": "OK",
        "cumulative_damage": damage,
        "rul_years": None,
        "reason": "Miner damage computed from supplied parameters; calendar RUL requires mission-profile duration scaling.",
    }


# -------------------- 4. Uncertainty & Sensitivity Analysis --------------------

def uncertainty_and_sensitivity_analysis(
    eval_fn: Callable[[dict[str, float]], float],
    nominal_inputs: dict[str, float],
    std_inputs: dict[str, float],
    n_mc: int = 300,
    seed: int = 42,
) -> dict[str, Any]:
    """Run Monte-Carlo uncertainty propagation and +/-1 sigma one-at-a-time sensitivity."""
    nominal_out = float(eval_fn(nominal_inputs))
    sensitivities: list[dict[str, float | str]] = []
    for k, val in nominal_inputs.items():
        sigma = float(std_inputs.get(k, 0.0))
        if sigma <= 0:
            sensitivities.append({"parameter": k, "delta_plus": 0.0, "delta_minus": 0.0, "sensitivity_span": 0.0})
            continue
        hi_in = dict(nominal_inputs, **{k: val + sigma})
        lo_in = dict(nominal_inputs, **{k: val - sigma})
        y_hi = float(eval_fn(hi_in))
        y_lo = float(eval_fn(lo_in))
        sensitivities.append(
            {
                "parameter": k,
                "delta_plus": y_hi - nominal_out,
                "delta_minus": y_lo - nominal_out,
                "sensitivity_span": abs(y_hi - y_lo),
            }
        )

    rng = np.random.default_rng(seed)
    mc_vals = []
    for _ in range(n_mc):
        sample = {
            k: float(nominal_inputs[k] + rng.normal(0.0, std_inputs.get(k, 0.0)))
            for k in nominal_inputs
        }
        mc_vals.append(float(eval_fn(sample)))
    mc_arr = np.asarray(mc_vals, dtype=float)
    return {
        "nominal_output": nominal_out,
        "mc_mean": float(np.mean(mc_arr)),
        "mc_std": float(np.std(mc_arr)),
        "ci_95_low": float(np.percentile(mc_arr, 2.5)),
        "ci_95_high": float(np.percentile(mc_arr, 97.5)),
        "sensitivities": sorted(sensitivities, key=lambda x: float(x["sensitivity_span"]), reverse=True),
    }


# -------------------- 5. AEGMO Capability Registry & Applicability Checker --------------------

MODEL_CAPABILITY_REGISTRY: list[dict[str, Any]] = [
    {
        "model_family": "pv_power_physics_baseline",
        "display_name": "PV Array Physics Baseline",
        "category": "Electrical / Performance",
        "required_signals": ["irradiance_wm2", "ambient_temp_c", "ac_power_kw"],
        "required_config": ["rack_area_m2"],
        "optional_signals": ["wind_speed_ms"],
        "assumptions": ["Plane-of-array / GTI irradiance alignment", "Nominal module efficiency ~16.5%"],
        "prohibited_claims": ["Does not diagnose internal IGBT junction temperature"],
    },
    {
        "model_family": "pv_power_ml_suite",
        "display_name": "PV Power Context Regression Suite (RF / GB / HistGB / GPR / Hybrid)",
        "category": "Electrical / Performance",
        "required_signals": ["irradiance_wm2", "ambient_temp_c", "ac_power_kw"],
        "required_config": [],
        "optional_signals": ["relative_humidity_pct", "wind_speed_ms", "cloud_cover_pct", "rack_area_m2"],
        "assumptions": ["Stationary array configuration during monitoring window"],
        "prohibited_claims": ["Cannot infer thermal degradation without thermal telemetry"],
    },
    {
        "model_family": "efficiency_loss_calculator",
        "display_name": "Deterministic Conversion Efficiency & Loss Model",
        "category": "Electrical Engineering",
        "required_signals": ["dc_power_kw", "ac_power_kw"],
        "required_config": [],
        "optional_signals": ["dc_voltage_v", "dc_current_a"],
        "assumptions": ["Time-synchronized DC and AC power sensors"],
        "prohibited_claims": ["Total losses (P_dc - P_ac) must not be equated with IGBT semiconductor losses"],
    },
    {
        "model_family": "thermal_rc_physics",
        "display_name": "Steady-State / Dynamic Thermal RC Model",
        "category": "Thermal Engineering",
        "required_signals": ["heatsink_temp_c", "estimated_losses_kw"],
        "required_config": ["rth_jc_c_per_kw"],
        "optional_signals": ["ambient_temp_c"],
        "assumptions": ["Lumped thermal impedance R_th(j-c) valid within rated cooling regime"],
        "prohibited_claims": ["Blocked unless calibrated thermal RC parameters exist (or explicitly flagged as uncalibrated demo)"],
    },
    {
        "model_family": "thermal_ml_hybrid_suite",
        "display_name": "Inverter Junction Temperature ML & Hybrid Residual Suite",
        "category": "Thermal ML",
        "required_signals": ["irradiance_wm2", "ambient_temp_c", "heatsink_temp_c", "junction_temp_c"],
        "required_config": [],
        "optional_signals": ["ac_power_kw", "dc_power_kw", "estimated_losses_kw", "wind_speed_ms"],
        "assumptions": ["Target junction_temp_c provenance determines whether metrics reflect field truth or synthetic proxy"],
        "prohibited_claims": ["Never report synthetic proxy MAE/R² as real measured IGBT junction-temperature accuracy"],
    },
    {
        "model_family": "anomaly_detection_suite",
        "display_name": "Unsupervised Anomaly Detection (IsolationForest / Statistical / Rolling)",
        "category": "Anomaly Detection",
        "required_signals": ["ac_power_kw"],
        "required_config": [],
        "optional_signals": ["irradiance_wm2", "ambient_temp_c", "heatsink_temp_c", "junction_temp_c"],
        "assumptions": ["Majority of baseline window represents normal operating envelope"],
        "prohibited_claims": ["Anomaly score alone is not proof of permanent physical degradation (requires CPDU persistence & quality gate)"],
    },
    {
        "model_family": "fault_classifier_suite",
        "display_name": "Supervised Fault Classification (RF / GB)",
        "category": "Fault Diagnosis",
        "required_signals": ["scenario_label", "ac_power_kw"],
        "required_config": [],
        "optional_signals": ["heatsink_temp_c", "junction_temp_c", "grid_frequency_hz", "power_factor"],
        "assumptions": ["Multi-class labels present with >= 2 classes and sufficient support"],
        "prohibited_claims": ["Synthetic fault labels cannot validate real field fault diagnosis accuracy"],
    },
    {
        "model_family": "rainflow_igbt_fatigue",
        "display_name": "Rainflow Thermal Cycle & IGBT Fatigue Model",
        "category": "Reliability / RUL",
        "required_signals": ["junction_temp_c"],
        "required_config": ["fatigue_curve_available"],
        "optional_signals": [],
        "assumptions": ["Validated Coffin-Manson / Bayerer lifetime curve for exact IGBT module"],
        "prohibited_claims": ["Component RUL and absolute Miner damage are blocked unless fatigue curve parameters are verified"],
    },
]


def rank_value_of_information(
    applicability_results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Rank missing signals and configuration parameters using a documented transparent VOI triage formula.

    Scoring formula (engineering triage heuristic, NOT an empirical expected monetary dollar value):
        voi_score = round(0.45 * model_unlock_share + 0.35 * impact_weight + 0.20 * feasibility_weight, 3)
    """
    voi_catalog = {
        "heatsink_temp_c": {
            "impact_weight": 0.92,
            "feasibility_weight": 0.90,
            "expected_uncertainty_reduction": "HIGH",
            "decision_impact": "Enables thermal boundary condition for RC & ML Tj estimation",
            "measurement_cost": "LOW",
            "availability": "Common SCADA / heatsink NTC channel",
            "feasibility": "HIGH",
        },
        "dc_power_kw": {
            "impact_weight": 0.90,
            "feasibility_weight": 0.88,
            "expected_uncertainty_reduction": "HIGH",
            "decision_impact": "Unlocks conversion efficiency and total conversion loss balance",
            "measurement_cost": "LOW",
            "availability": "Standard inverter DC bus telemetry",
            "feasibility": "HIGH",
        },
        "rth_jc_c_per_kw": {
            "impact_weight": 0.85,
            "feasibility_weight": 0.95,
            "expected_uncertainty_reduction": "HIGH",
            "decision_impact": "Calibrates steady-state/dynamic RC junction-to-case temperature rise",
            "measurement_cost": "NONE (Datasheet)",
            "availability": "IGBT module manufacturer datasheet",
            "feasibility": "HIGH",
        },
        "junction_temp_c": {
            "impact_weight": 0.98,
            "feasibility_weight": 0.25,
            "expected_uncertainty_reduction": "VERY_HIGH",
            "decision_impact": "Provides direct/bench ground truth for thermal model validation",
            "measurement_cost": "HIGH",
            "availability": "Specialized optical/Vce(sat) measurement",
            "feasibility": "LOW",
        },
        "fatigue_curve_available": {
            "impact_weight": 0.80,
            "feasibility_weight": 0.65,
            "expected_uncertainty_reduction": "HIGH",
            "decision_impact": "Unlocks Miner's rule IGBT cumulative damage assessment",
            "measurement_cost": "LOW (Datasheet / Reliability Lab)",
            "availability": "Semiconductor power-cycling curves (Coffin-Manson / Bayerer)",
            "feasibility": "MEDIUM",
        },
        "rack_area_m2": {
            "impact_weight": 0.75,
            "feasibility_weight": 0.95,
            "expected_uncertainty_reduction": "MEDIUM",
            "decision_impact": "Enables physical PV array baseline expected power calculation",
            "measurement_cost": "NONE (As-built)",
            "availability": "Plant design documentation",
            "feasibility": "HIGH",
        },
    }

    missing_items: set[str] = set()
    unlocked_by: dict[str, list[str]] = {}
    blocked_total = 0
    for app in applicability_results:
        if not app["applicable"]:
            blocked_total += 1
            for m in app.get("missing_signals", []) + app.get("missing_config", []):
                missing_items.add(m)
                unlocked_by.setdefault(m, []).append(app["model_family"])

    denom = max(1, blocked_total)
    ranked = []
    for item in missing_items:
        models_unlocked = unlocked_by.get(item, [])
        unlock_share = min(1.0, len(models_unlocked) / denom)
        meta = dict(
            voi_catalog.get(
                item,
                {
                    "impact_weight": 0.55,
                    "feasibility_weight": 0.55,
                    "expected_uncertainty_reduction": "MEDIUM",
                    "decision_impact": f"Unlocks {', '.join(models_unlocked)}",
                    "measurement_cost": "UNKNOWN",
                    "availability": "Site/engineering check required",
                    "feasibility": "MEDIUM",
                },
            )
        )
        imp_w = float(meta.pop("impact_weight", 0.55))
        feas_w = float(meta.pop("feasibility_weight", 0.55))
        voi_score = round(0.45 * unlock_share + 0.35 * imp_w + 0.20 * feas_w, 3)
        ranked.append(
            {
                "missing_item": item,
                "unlocks_models": models_unlocked,
                "unlock_share": round(unlock_share, 3),
                "impact_weight": imp_w,
                "feasibility_weight": feas_w,
                "voi_score": voi_score,
                "scoring_method": "HEURISTIC_TRIAGE_INDEX (NOT empirical monetary VOI)",
                "formula": "0.45*(unlocked/blocked) + 0.35*impact_weight + 0.20*feasibility_weight",
                **meta,
            }
        )
    return sorted(ranked, key=lambda x: x["voi_score"], reverse=True)


def detect_drift_cusum_ewma(
    residuals: pd.Series | np.ndarray,
    ewma_alpha: float = 0.2,
    cusum_k: float = 0.5,
    cusum_h: float = 5.0,
) -> dict[str, Any]:
    """Deterministic CUSUM and EWMA residual shift/drift detectors."""
    r = np.asarray(residuals, dtype=float)
    r = np.nan_to_num(r, nan=0.0)
    sigma = max(float(np.std(r[: min(len(r), 200)])), 0.25) if len(r) else 1.0
    z = r / sigma

    ewma = np.zeros_like(z)
    cusum_pos = np.zeros_like(z)
    cusum_neg = np.zeros_like(z)
    for i in range(len(z)):
        prev_e = ewma[i - 1] if i > 0 else 0.0
        ewma[i] = ewma_alpha * z[i] + (1.0 - ewma_alpha) * prev_e
        prev_p = cusum_pos[i - 1] if i > 0 else 0.0
        prev_n = cusum_neg[i - 1] if i > 0 else 0.0
        cusum_pos[i] = max(0.0, prev_p + z[i] - cusum_k)
        cusum_neg[i] = max(0.0, prev_n - z[i] - cusum_k)

    ewma_thresh = 2.5 * np.sqrt(ewma_alpha / (2.0 - ewma_alpha))
    ewma_flags = np.abs(ewma) > ewma_thresh
    cusum_flags = (cusum_pos > cusum_h) | (cusum_neg > cusum_h)
    return {
        "ewma_series": ewma,
        "cusum_max_series": np.maximum(cusum_pos, cusum_neg),
        "ewma_flagged_count": int(np.sum(ewma_flags)),
        "cusum_flagged_count": int(np.sum(cusum_flags)),
        "change_points": np.where(np.diff(cusum_flags.astype(int), prepend=0) == 1)[0].tolist(),
    }


def check_model_applicability(
    df: pd.DataFrame,
    asset_config: dict[str, Any] | None = None,
    provenance_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Evaluate AEGMO capability registry against available signals, asset config, and provenance."""
    cfg = asset_config or {}
    prov = provenance_map or {}
    available_cols = {c for c in df.columns if df[c].notna().any()} if not df.empty else set()
    results: list[dict[str, Any]] = []

    for spec in MODEL_CAPABILITY_REGISTRY:
        missing_sigs = [s for s in spec["required_signals"] if s not in available_cols]
        missing_cfg = []
        for c in spec["required_config"]:
            val = cfg.get(c)
            if val is None or val is False or (isinstance(val, (int, float)) and val <= 0):
                missing_cfg.append(c)

        # Special rule for fault classifier: needs >=2 distinct labels
        extra_block = None
        if spec["model_family"] == "fault_classifier_suite" and "scenario_label" in available_cols:
            if df["scenario_label"].nunique() < 2:
                extra_block = "Requires at least 2 distinct fault/scenario classes."

        if missing_sigs or missing_cfg or extra_block:
            status = "MODEL_NOT_APPLICABLE"
            applicable = False
            reasons = []
            if missing_sigs:
                reasons.append(f"Missing signals: {', '.join(missing_sigs)}")
            if missing_cfg:
                reasons.append(f"Missing asset config: {', '.join(missing_cfg)}")
            if extra_block:
                reasons.append(extra_block)
            reason = "; ".join(reasons)
        else:
            # Check whether inputs rely on synthetic proxies
            uses_synthetic = any(
                "synthetic" in str(prov.get(s, "")).lower() or "synthetic" in str(df.get("data_origin", pd.Series([""])).iloc[0]).lower()
                for s in spec["required_signals"]
            )
            if uses_synthetic:
                status = "SUPPORTED_WITH_LIMITATIONS"
                reason = "Applicable on available schema, but relies on synthetic proxy/scenario values (not field calibration)."
            else:
                status = "SUPPORTED"
                reason = "All required signals and parameters satisfied with measured/verified inputs."
            applicable = True

        results.append(
            {
                "model_family": spec["model_family"],
                "display_name": spec["display_name"],
                "category": spec["category"],
                "applicable": applicable,
                "applicability_status": status,
                "missing_signals": missing_sigs,
                "missing_config": missing_cfg,
                "reason": reason,
                "assumptions": spec["assumptions"],
                "prohibited_claims": spec["prohibited_claims"],
            }
        )
    return results


# Re-export Phase 4 PV inverter physics, thermal RC & fatigue helpers
from engineering.inverter import (  # noqa: E402, F401
    compute_bayerer_lifetime_and_miner_damage,
    compute_capacitor_ageing,
    compute_igbt_conduction_and_switching_losses,
    solve_thermal_rc_network,
)


