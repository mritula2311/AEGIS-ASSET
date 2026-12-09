"""Governed Parameter, Signal & Threshold Configuration Registries for AEGIS (Zero-Hardcoding Layer)."""
from __future__ import annotations

import json
from typing import Any

from config import MANIFESTS_DATA_DIR

THRESHOLD_POLICY_VERSION = "1.0.0"
THRESHOLD_POLICY_FILE = MANIFESTS_DATA_DIR / "threshold_policy_v1.json"

# All 16 canonical PV inverter monitoring parameters (Section 4 of realignment spec)
PARAMETER_METADATA_REGISTRY: list[dict[str, Any]] = [
    {
        "parameter": "dc_voltage_v",
        "display_name": "DC Input Voltage",
        "unit": "V",
        "significance": "DC string / bus operating voltage condition",
        "model_dependencies": ["efficiency_loss_calculator"],
        "operating_range": None,
        "range_source": "Requires inverter datasheet DC MPPT / V_dc,max specification",
    },
    {
        "parameter": "dc_current_a",
        "display_name": "DC Input Current",
        "unit": "A",
        "significance": "DC array electrical loading",
        "model_dependencies": ["efficiency_loss_calculator"],
        "operating_range": None,
        "range_source": "Requires inverter datasheet I_dc,max specification",
    },
    {
        "parameter": "dc_power_kw",
        "display_name": "DC Input Power",
        "unit": "kW",
        "significance": "Electrical power available at inverter DC terminals",
        "model_dependencies": ["efficiency_loss_calculator"],
        "operating_range": {"min": 0.0, "max_from_config": "rated_power_kw"},
        "range_source": "Non-negative physical power; upper limit from configured rated capacity",
    },
    {
        "parameter": "ac_voltage_v",
        "display_name": "AC Output Voltage",
        "unit": "V",
        "significance": "Grid-side AC output voltage condition (detects over/under-voltage limits)",
        "model_dependencies": ["fault_classifier_suite"],
        "operating_range": None,
        "range_source": "Requires configured nominal grid voltage & interconnection code",
    },
    {
        "parameter": "ac_current_a",
        "display_name": "AC Output Current",
        "unit": "A",
        "significance": "AC output electrical current loading & current-limit saturation",
        "model_dependencies": ["fault_classifier_suite"],
        "operating_range": None,
        "range_source": "Requires inverter datasheet I_ac,max specification",
    },
    {
        "parameter": "ac_power_kw",
        "display_name": "AC Output Power",
        "unit": "kW",
        "significance": "Delivered inverter active electrical output power",
        "model_dependencies": ["pv_power_physics_baseline", "pv_power_ml_suite", "efficiency_loss_calculator", "anomaly_detection_suite"],
        "operating_range": {"min": 0.0, "max_from_config": "rated_power_kw"},
        "range_source": "Non-negative export power; clipping limit from configured rated_power_kw",
    },
    {
        "parameter": "power_factor",
        "display_name": "Power Factor",
        "unit": "—",
        "significance": "AC reactive-power dispatch / curtailment indicator",
        "model_dependencies": ["fault_classifier_suite"],
        "operating_range": {"min": -1.0, "max": 1.0},
        "range_source": "Physical power factor definition [-1, 1]",
    },
    {
        "parameter": "efficiency_pct",
        "display_name": "Conversion Efficiency",
        "unit": "%",
        "significance": "DC-to-AC conversion efficiency (100 * P_ac / P_dc)",
        "model_dependencies": ["efficiency_loss_calculator"],
        "operating_range": {"min": 80.0, "max": 99.8},
        "range_source": "Requires measured dc_power_kw & ac_power_kw; valid above min load gate",
    },
    {
        "parameter": "irradiance_wm2",
        "display_name": "Irradiance (POA / GTI)",
        "unit": "W/m²",
        "significance": "Primary solar irradiance input condition",
        "model_dependencies": ["pv_power_physics_baseline", "pv_power_ml_suite", "thermal_ml_hybrid_suite"],
        "operating_range": {"min": 0.0, "max": 1400.0},
        "range_source": "Physical solar irradiance envelope at Earth surface",
    },
    {
        "parameter": "ambient_temp_c",
        "display_name": "Ambient Temperature",
        "unit": "°C",
        "significance": "Environmental thermal boundary & module cell temperature driver",
        "model_dependencies": ["pv_power_physics_baseline", "pv_power_ml_suite", "thermal_ml_hybrid_suite"],
        "operating_range": {"min": -30.0, "max": 60.0},
        "range_source": "Meteorological terrestrial ambient bounds",
    },
    {
        "parameter": "heatsink_temp_c",
        "display_name": "Heatsink Temperature",
        "unit": "°C",
        "significance": "Inverter cooling stage thermal condition",
        "model_dependencies": ["thermal_rc_physics", "thermal_ml_hybrid_suite"],
        "operating_range": None,
        "range_source": "Requires configured heatsink alarm threshold per inverter hardware",
    },
    {
        "parameter": "junction_temp_c",
        "display_name": "IGBT Junction Temperature",
        "unit": "°C",
        "significance": "Power semiconductor thermal stress and derating trigger",
        "model_dependencies": ["thermal_ml_hybrid_suite", "rainflow_igbt_fatigue"],
        "operating_range_from_config": "tj_max_c",
        "range_source": "Requires IGBT module datasheet T_j,max (unless explicitly flagged synthetic demo)",
    },
    {
        "parameter": "switching_frequency_hz",
        "display_name": "IGBT Switching Frequency",
        "unit": "Hz",
        "significance": "PWM switching loss driver for semiconductor loss decomposition",
        "model_dependencies": ["thermal_rc_physics"],
        "operating_range": None,
        "range_source": "Requires inverter PWM carrier configuration",
    },
    {
        "parameter": "estimated_losses_kw",
        "display_name": "Estimated Semiconductor / Conversion Losses",
        "unit": "kW",
        "significance": "Total or semiconductor heat dissipation driving thermal RC model",
        "model_dependencies": ["thermal_rc_physics", "thermal_ml_hybrid_suite"],
        "operating_range": {"min": 0.0, "max": None},
        "range_source": "Derived from P_dc - P_ac (total loss) unless switch-level datasheet supplied",
    },
    {
        "parameter": "cooling_condition",
        "display_name": "Cooling System Condition",
        "unit": "Configured unit",
        "significance": "Forced-air fan / liquid cooling health & airflow status",
        "model_dependencies": ["thermal_rc_physics"],
        "operating_range": None,
        "range_source": "Requires fan RPM / airflow / pump telemetry",
    },
    {
        "parameter": "wind_speed_ms",
        "display_name": "Wind Speed",
        "unit": "m/s",
        "significance": "Convective cooling influence on PV modules & outdoor enclosures",
        "model_dependencies": ["pv_power_ml_suite", "thermal_ml_hybrid_suite"],
        "operating_range": {"min": 0.0, "max": 50.0},
        "range_source": "Meteorological surface wind bounds",
    },
]

DEFAULT_THRESHOLD_POLICY: dict[str, Any] = {
    "policy_version": THRESHOLD_POLICY_VERSION,
    "policy_source": "AEGIS Governed Engineering Threshold Policy (configurable; not OEM site calibration)",
    "min_expected_power_kw": {
        "value": 2.0,
        "unit": "kW",
        "rationale": "Minimum expected AC output floor to exclude nighttime/low-irradiance division amplification.",
    },
    "derating_suspected_pct": {
        "value": 8.0,
        "unit": "%",
        "rationale": "Screening threshold where (P_expected - P_actual)/P_expected exceeds typical daytime irradiance noise.",
    },
    "derating_confirmed_pct": {
        "value": 15.0,
        "unit": "%",
        "rationale": "Confirmed active output reduction requiring mechanism discrimination and persistence check.",
    },
    "derating_severe_pct": {
        "value": 25.0,
        "unit": "%",
        "rationale": "Severe AC output derating/curtailment threshold raising HIGH alert priority.",
    },
    "min_consecutive_intervals": {
        "value": 3,
        "unit": "intervals",
        "rationale": "Persistence count required to separate sustained derating events from transient cloud passage.",
    },
    "efficiency_drop_warn_pct": {
        "value": 2.0,
        "unit": "percentage points",
        "rationale": "Efficiency drop vs rolling clean high-load baseline efficiency indicating elevated conversion losses.",
    },
    "efficiency_drop_crit_pct": {
        "value": 4.0,
        "unit": "percentage points",
        "rationale": "Critical conversion efficiency degradation threshold when DC and AC power are both measured.",
    },
    "cpdu_qmin": {
        "value": 0.70,
        "unit": "0-1 quality score",
        "rationale": "Minimum sensor quality gate score before attributing output loss to physical degradation.",
    },
    "synthetic_demo_tj_limit_c": {
        "value": 115.0,
        "unit": "°C",
        "rationale": "SYNTHETIC_PROXY benchmark reference limit only; NEVER applied to field assets without datasheet T_j,max.",
    },
}


def get_threshold_policy() -> dict[str, Any]:
    """Load persisted threshold policy if available, otherwise return governed default policy and persist it."""
    if THRESHOLD_POLICY_FILE.exists():
        try:
            loaded = json.loads(THRESHOLD_POLICY_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and "min_expected_power_kw" in loaded:
                return loaded
        except Exception:
            pass
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    THRESHOLD_POLICY_FILE.write_text(json.dumps(DEFAULT_THRESHOLD_POLICY, indent=2), encoding="utf-8")
    return dict(DEFAULT_THRESHOLD_POLICY)


def save_threshold_policy(updates: dict[str, Any]) -> dict[str, Any]:
    """Update numeric threshold values in the governed policy file with version tracking."""
    policy = get_threshold_policy()
    for key, val in updates.items():
        if key in policy and isinstance(policy[key], dict) and "value" in policy[key]:
            policy[key]["value"] = float(val) if key != "min_consecutive_intervals" else int(val)
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    THRESHOLD_POLICY_FILE.write_text(json.dumps(policy, indent=2), encoding="utf-8")
    return policy


# Explicit engineering requirements for full IGBT thermal and conversion efficiency validation on public data
DATA_REQUIREMENTS_FULL_THERMAL_VALIDATION: list[dict[str, str]] = [
    {
        "item": "dc_power_kw (or dc_voltage_v + dc_current_a)",
        "category": "Electrical Telemetry",
        "why_required": "Direct conversion efficiency Eff = (P_ac / P_dc) × 100 and total inverter loss P_loss = P_dc - P_ac.",
        "current_public_status": "Absent in Zenodo 17775544 (AC power & meteorology only).",
    },
    {
        "item": "heatsink_temp_c & cooling_condition",
        "category": "Thermal Boundary Telemetry",
        "why_required": "Establishes the measurable thermal boundary at the inverter baseplate/heatsink and separates fan/cooling faults from ambient heating.",
        "current_public_status": "Absent in Zenodo 17775544.",
    },
    {
        "item": "rth_jc_c_per_kw, rth_ca_c_per_kw & cth_j_per_c",
        "category": "IGBT Datasheet Parameters",
        "why_required": "Calibrates steady-state and transient Foster/Cauer RC networks for junction temperature estimation.",
        "current_public_status": "Unconfigured in public dataset metadata (must come from verified inverter BOM).",
    },
    {
        "item": "switching_frequency_hz & Vce(sat)/Esw curves",
        "category": "Semiconductor Loss Model",
        "why_required": "Separates IGBT conduction & switching losses from DC bus/filter/magnetic losses.",
        "current_public_status": "Absent; total losses P_dc - P_ac cannot be equated with IGBT losses alone.",
    },
    {
        "item": "junction_temp_c (direct or validated Vce(sat) proxy)",
        "category": "Ground-Truth Validation",
        "why_required": "Validates thermal predictions against real inverter IGBT measurements rather than synthetic benchmark equations.",
        "current_public_status": "Available only as SYNTHETIC_PROXY in synthetic_pv_benchmark.",
    },
    {
        "item": "fatigue_curve_params (A, beta1, Ea_ev)",
        "category": "Power-Cycling Reliability",
        "why_required": "Enables Miner cumulative fatigue damage and calibrated IGBT lifetime assessment from Rainflow ΔTj cycles.",
        "current_public_status": "Blocked without manufacturer Bayerer / Coffin-Manson curves.",
    },
]

# ==================== Versioned Multi-Asset Parameter Registry (Phase 3) ====================

PARAMETER_REGISTRY_VERSION = "2.0.0"

PROVENANCE_CATEGORIES = (
    "MEASURED_PUBLIC",
    "DERIVED_FROM_MEASURED",
    "PUBLISHED_REFERENCE",
    "SYNTHETIC_PROXY",
    "USER_SUPPLIED",
    "UNKNOWN",
)

VERSIONED_PARAMETER_REGISTRY: list[dict[str, Any]] = [
    # --- PV Inverter Parameters ---
    {
        "parameter_id": "PV-NOCT-C",
        "name": "nominal_operating_cell_temp_c",
        "numerical_value": 45.0,
        "distribution": "Normal(mean=45.0, std=2.0)",
        "unit": "°C",
        "asset_scope": "PV_INVERTER",
        "component_scope": "PV_ARRAY_INTERFACE",
        "source": "Standard PV module NOCT baseline (IEC 61215 convention); used in expected_pv_power_baseline",
        "source_page": "engineering/models.py baseline",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "[42.0, 48.0] °C",
        "validity_conditions": "Open-rack crystalline Si PV array baseline; NOT site-calibrated if module datasheet specifies custom NOCT.",
        "effective_date": "2026-12-09",
        "approval_status": "APPROVED_BASELINE",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-IGBT-RTH-JC-IFS150",
        "name": "rth_jc_c_per_kw_ifs150",
        "numerical_value": 200.0,  # 0.20 K/W = 200 C/kW
        "distribution": "Fixed Datasheet (±5% tolerance in MC)",
        "unit": "°C/kW (0.20 K/W)",
        "asset_scope": "PV_INVERTER",
        "component_scope": "IGBT_POWER_SEMICONDUCTOR",
        "source": "Ribeiro et al. (2024) Eletrônica de Potência 29, IFS150B12N3E-B31 Table 2",
        "source_page": "p. 3",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "±5% in MC simulation (Ribeiro p. 6)",
        "validity_conditions": "Valid ONLY for Infineon IFS150B12N3E-B31 (1200V/150A) 40 kW inverter reference; NEVER auto-apply to unknown Zenodo inverters.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-IGBT-RTH-CH-IFS150",
        "name": "rth_ch_c_per_kw_ifs150",
        "numerical_value": 83.0,  # 0.083 K/W
        "distribution": "Fixed Datasheet (±5% TIM tolerance)",
        "unit": "°C/kW (0.083 K/W)",
        "asset_scope": "PV_INVERTER",
        "component_scope": "IGBT_TIM_INTERFACE",
        "source": "Ribeiro et al. (2024) IFS150B12N3E-B31 Table 2",
        "source_page": "p. 3",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "[0.075, 0.095] K/W",
        "validity_conditions": "Valid ONLY for IFS150B12N3E-B31 with specified thermal interface grease.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-IGBT-RTH-HA-FA",
        "name": "rth_ha_forced_air_c_per_kw",
        "numerical_value": 60.0,  # 0.06 K/W
        "distribution": "Condition-dependent",
        "unit": "°C/kW (0.06 K/W)",
        "asset_scope": "PV_INVERTER",
        "component_scope": "COOLING_SYSTEM",
        "source": "Ribeiro et al. (2024) forced-air heatsink benchmark",
        "source_page": "p. 3",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Degrades above 1.35x if fan fails or dust fouls fins",
        "validity_conditions": "Valid only for clean 40 kW forced-air heatsink benchmark; never apply silently to natural-convection or liquid-cooled units.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-IGBT-BAYERER-A",
        "name": "bayerer_A_gen4",
        "numerical_value": 9.34e14,
        "distribution": "Normal ±20% (3-sigma) in MC-SP",
        "unit": "cycles·K^(-beta1)·s^(-beta3)·A^(-beta4)·V^(-beta5)·um^(-beta6)",
        "asset_scope": "PV_INVERTER",
        "component_scope": "IGBT_POWER_SEMICONDUCTOR",
        "source": "Ribeiro et al. (2024) Table 3 / Sangwongwanich et al. (2020) p. 5 (Bayerer CIPS 2008 4th-gen IGBT)",
        "source_page": "Ribeiro p. 5-6; Sangwongwanich p. 5",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "±20% at 3-sigma (Ribeiro p. 6)",
        "validity_conditions": "Valid for 45 K <= DeltaTj <= 150 K, 20 C <= Tjm <= 120 C, 1 s <= ton <= 15 s (Table 3 Ribeiro p. 5).",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-IGBT-BAYERER-BETA1",
        "name": "bayerer_beta1",
        "numerical_value": -4.416,
        "distribution": "Fixed Empirical Exponent",
        "unit": "dimensionless",
        "asset_scope": "PV_INVERTER",
        "component_scope": "IGBT_POWER_SEMICONDUCTOR",
        "source": "Ribeiro et al. (2024) Table 3 (Bayerer CIPS 2008)",
        "source_page": "p. 5",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Empirical exponent on DeltaTj; valid [45 K, 150 K]",
        "validity_conditions": "Applies with bayerer_A = 9.34e14; must NOT be mixed with SKiM63 Alavi (2024) coefficients.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-IGBT-BAYERER-BETA2",
        "name": "bayerer_beta2",
        "numerical_value": 1285.0,
        "distribution": "Fixed Empirical Constant",
        "unit": "K",
        "asset_scope": "PV_INVERTER",
        "component_scope": "IGBT_POWER_SEMICONDUCTOR",
        "source": "Ribeiro et al. (2024) Table 3 (Bayerer CIPS 2008)",
        "source_page": "p. 5",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Valid for 20 C <= Tjm <= 120 C",
        "validity_conditions": "Uses absolute temperature Tjm in K (T_j,min + 273.15) inside exp(beta2 / T_K).",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-ZENODO-TJ-UNMEASURED",
        "name": "zenodo_17775544_tj_and_rth",
        "numerical_value": None,
        "distribution": "UNKNOWN",
        "unit": "°C / °C·kW^-1",
        "asset_scope": "PV_INVERTER",
        "component_scope": "IGBT_POWER_SEMICONDUCTOR",
        "source": "Zenodo 17775544 dataset metadata inspection",
        "source_page": "Dataset schema",
        "provenance": "UNKNOWN",
        "uncertainty_range": "Unmeasured in Zenodo 17775544",
        "validity_conditions": "Blocks calibrated thermal RC & field IGBT RUL unless USER_SUPPLIED parameters + heatsink telemetry exist.",
        "effective_date": "2026-12-09",
        "approval_status": "BLOCKED_UNSUPPLIED",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    # --- Power Transformer Parameters ---
    {
        "parameter_id": "TRF-IEC-TREF-110",
        "name": "iec_tref_thermally_upgraded_c",
        "numerical_value": 110.0,
        "distribution": "Fixed Standard Reference",
        "unit": "°C",
        "asset_scope": "POWER_TRANSFORMER",
        "component_scope": "CELLULOSE_INSULATION",
        "source": "IEC 60076-7 (2018) cited in Achour et al. (2026) Eq. 12",
        "source_page": "Achour p. 13-14",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "0 (standard reference point for thermally upgraded paper)",
        "validity_conditions": "Thermally upgraded Kraft paper only (use 98 C for non-thermally upgraded per Ramirez 2025 p. 5).",
        "effective_date": "2026-12-09",
        "approval_status": "APPROVED_STANDARD",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "TRF-IEC-ARRHENIUS-EAR",
        "name": "iec_arrhenius_ea_over_r_k",
        "numerical_value": 15000.0,
        "distribution": "Fixed IEC Standard Constant",
        "unit": "K",
        "asset_scope": "POWER_TRANSFORMER",
        "component_scope": "CELLULOSE_INSULATION",
        "source": "IEC 60076-7 Arrhenius ageing law; Achour et al. (2026) Eq. 12",
        "source_page": "Achour p. 14",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Sensitive to paper moisture & oxygen content in field oil",
        "validity_conditions": "Requires absolute Kelvin temperatures (T_hs + 273.15) and rated insulation life t_paperlife.",
        "effective_date": "2026-12-09",
        "approval_status": "APPROVED_STANDARD",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "TRF-SIERRA-DTHR",
        "name": "delta_theta_hr_c_1100kva",
        "numerical_value": 15.1,
        "distribution": "Fixed Heat-Run Test Spec",
        "unit": "°C (K)",
        "asset_scope": "POWER_TRANSFORMER",
        "component_scope": "WINDING_THERMAL_SUBSYSTEM",
        "source": "Ramirez et al. (2025) Table 1 (1100 kVA 22/0.4 kV natural-ester PV transformer)",
        "source_page": "p. 7",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Unit-specific heat-run measurement",
        "validity_conditions": "Valid ONLY for the Table 1 1100 kVA reference transformer (k21=2.32, k22=2.05, tau_0=266.8 min, tau_w=9.75 min).",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "TRF-SIERRA-TAU-O",
        "name": "tau_o_min_1100kva",
        "numerical_value": 266.8,
        "distribution": "Fixed Heat-Run Test Spec",
        "unit": "min",
        "asset_scope": "POWER_TRANSFORMER",
        "component_scope": "TRANSFORMER_OIL",
        "source": "Ramirez et al. (2025) Table 1 (IEC 60076-7)",
        "source_page": "p. 7",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Cooling-mode dependent (KNAN)",
        "validity_conditions": "Unit-specific top-oil time constant; also requires winding exponent y.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "TRF-SIERRA-TAU-W",
        "name": "tau_w_min_1100kva",
        "numerical_value": 9.75,
        "distribution": "Fixed Heat-Run Test Spec",
        "unit": "min",
        "asset_scope": "POWER_TRANSFORMER",
        "component_scope": "WINDING_THERMAL_SUBSYSTEM",
        "source": "Ramirez et al. (2025) Table 1",
        "source_page": "p. 7",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Unit-specific",
        "validity_conditions": "Paired with k21=2.32, k22=2.05 from Table 1 (Ramirez p. 7).",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_DEVICE_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    # --- BESS Parameters ---
    {
        "parameter_id": "BESS-NMC-SLB-R0",
        "name": "ecm_r0_slb_nmc_mohm",
        "numerical_value": 2.8,
        "distribution": "SOC & Temp dependent nominal HPPC value",
        "unit": "mOhm",
        "asset_scope": "BESS",
        "component_scope": "BESS_CELL",
        "source": "Wang et al. (2026) Computation 14:47 Table 3 (Second-life NMC Li-ion HPPC at 25 C)",
        "source_page": "p. 14",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "Grows with R_growth and drops at higher temperature",
        "validity_conditions": "NMC second-life cell chemistry ONLY (R1=1.9 mOhm, C1=1800 F, R2=5.4 mOhm, C2=2000 F); NEVER transfer to LFP.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_CHEMISTRY_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "BESS-NMC-THERMAL-CORE",
        "name": "bess_thermal_c_core_j_per_k",
        "numerical_value": 420.0,
        "distribution": "Fixed cell thermal benchmark",
        "unit": "J/K",
        "asset_scope": "BESS",
        "component_scope": "BESS_CELL",
        "source": "Wang et al. (2026) Table 3 (2R/2C cell thermal model)",
        "source_page": "p. 4, 14",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "C_core=420 J/K, C_shell=380 J/K, R12=0.45 K/W, R1a=1.2 K/W",
        "validity_conditions": "Prismatic/pouch cell geometry from Wang 2026 Table 3; requires physical verification for other cell formats.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_CHEMISTRY_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "BESS-NMC-MICROGRID-CN",
        "name": "nmc_pouch_cell_nominal_ah",
        "numerical_value": 64.0,
        "distribution": "Uniform ±2.5% cell manufacturing tolerance",
        "unit": "Ah",
        "asset_scope": "BESS",
        "component_scope": "BESS_CELL",
        "source": "Ledro et al. (2026) Measurement: Energy 10:100091 Section 2",
        "source_page": "p. 2",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "±2.5% tolerance (Ledro p. 2)",
        "validity_conditions": "64 Ah NMC pouch cell (3.68 V nominal); partial-discharge SOH valid for C-rate <= 0.5 C, dSOC >= 3%.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_CHEMISTRY_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "BESS-NMC-PF-NOISE",
        "name": "pf_soh_sigma_m_pct",
        "numerical_value": 0.5,
        "distribution": "Gaussian measurement std in Particle Filter",
        "unit": "% SOH",
        "asset_scope": "BESS",
        "component_scope": "BESS_SYSTEM",
        "source": "Ledro et al. (2026) Table 5 PF configuration (N=1000 particles, SOH_EOL=65%)",
        "source_page": "p. 7",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "sigma_a=0.005, sigma_b=0.5, sigma_p=0.0005, sigma_q=0.1, sigma_m=0.5",
        "validity_conditions": "NMC linear trend PF RUL model (Ledro p. 5, 7); linear model unreliable under strong seasonal temp confounding.",
        "effective_date": "2026-12-09",
        "approval_status": "REFERENCE_CHEMISTRY_SPECIFIC",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "BESS-NASA-CAP-NOM",
        "name": "nasa_18650_nominal_capacity_ah",
        "numerical_value": 2.0,
        "distribution": "Fixed Datasheet Nominal (NASA PCoE 18650)",
        "unit": "Ah",
        "asset_scope": "BESS",
        "component_scope": "BESS_CELL",
        "source": "NASA PCoE Battery Aging Dataset (Zenodo 22964185 metadata: B0005, B0006, B0007, B0018)",
        "source_page": "Zenodo 22964185 battery_processed.csv",
        "provenance": "MEASURED_PUBLIC",
        "uncertainty_range": "Initial measured cells span 1.855-2.035 Ah",
        "validity_conditions": "2.0 Ah 18650 Li-ion cells cycled at ~24 C room temperature; EOL 1.40 Ah (70% SOH).",
        "effective_date": "2026-12-09",
        "approval_status": "APPROVED_PUBLIC_BENCHMARK",
        "version": PARAMETER_REGISTRY_VERSION,
    },
    {
        "parameter_id": "PV-CAP-VEXP-AL-ELEC",
        "name": "cap_voltage_exponent_al_electrolytic",
        "numerical_value": 3.0,
        "distribution": "Technology-specific literature typical (2.5-5.0)",
        "unit": "dimensionless",
        "asset_scope": "PV_INVERTER",
        "component_scope": "DC_LINK_CAPACITOR",
        "source": "Conventional Aluminum Electrolytic Arrhenius-voltage stress model (separate from film n_v~7-9)",
        "source_page": "engineering/inverter.py::compute_capacitor_ageing",
        "provenance": "PUBLISHED_REFERENCE",
        "uncertainty_range": "[2.5, 5.0] depending on capacitor series",
        "validity_conditions": "Requires dielectric verification (`ALUMINUM_ELECTROLYTIC`), core temp T_h, L_0, T_max; NEVER auto-applied.",
        "effective_date": "2026-12-09",
        "approval_status": "BLOCKED_REQUIRES_DATASHEET",
        "version": PARAMETER_REGISTRY_VERSION,
    },
]


def resolve_parameter(
    param_name: str,
    user_overrides: dict[str, Any] | None = None,
    allow_published_reference: bool = False,
) -> dict[str, Any]:
    """Resolve an engineering parameter without ever silently substituting UNKNOWN values."""
    overrides = user_overrides or {}
    if param_name in overrides and overrides[param_name] is not None:
        return {
            "name": param_name,
            "value": overrides[param_name],
            "provenance": "USER_SUPPLIED",
            "resolved": True,
            "reason": "Provided explicitly in asset configuration.",
        }
    for rec in VERSIONED_PARAMETER_REGISTRY:
        if rec["name"] == param_name or rec["parameter_id"] == param_name:
            if rec["numerical_value"] is not None and allow_published_reference and rec["provenance"] == "PUBLISHED_REFERENCE":
                return {
                    "name": param_name,
                    "value": rec["numerical_value"],
                    "provenance": "PUBLISHED_REFERENCE",
                    "resolved": True,
                    "source": f"{rec['source']} ({rec['source_page']})",
                    "validity_conditions": rec["validity_conditions"],
                }
            return {
                "name": param_name,
                "value": None,
                "provenance": rec["provenance"],
                "resolved": False,
                "reason": (
                    f"Parameter `{param_name}` requires explicit site configuration or verified reference opt-in "
                    f"({rec['validity_conditions']})."
                ),
            }
    return {
        "name": param_name,
        "value": None,
        "provenance": "UNKNOWN",
        "resolved": False,
        "reason": f"Parameter `{param_name}` is absent and not registered; cannot invent value.",
    }


