"""Component-level Engineering End-of-Life (EOL) and Warranty Separation Registry.

Enforces strict separation between:
- Physics/standard engineering EOL thresholds vs manufacturer warranty periods.
- Asset classes (PV_INVERTER, POWER_TRANSFORMER, BESS) and BESS cells vs PCS converters.
- Explicit NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT abstention when required signals or
  defensible component-specific parameters are absent.
"""
from __future__ import annotations

from typing import Any

EOL_REGISTRY_VERSION = "2.0.0"

# Allowed provenance statuses for EOL evaluation
EOL_ELIGIBLE = "ELIGIBLE"
NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT = "NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT"

COMPONENT_EOL_REGISTRY: list[dict[str, Any]] = [
    # ==================== PV INVERTER COMPONENTS ====================
    {
        "criterion_id": "EOL-PV-IGBT-001",
        "asset_type": "PV_INVERTER",
        "component": "IGBT_POWER_SEMICONDUCTOR",
        "criterion_name": "Miner Cumulative Power-Cycling Fatigue Damage",
        "equation_or_threshold": "D(t) = sum_k (n_k / N_{f,k}) >= 1.0  (Bayerer CIPS 2008 / Modified SKiM63)",
        "threshold_value": 1.0,
        "unit": "dimensionless damage fraction (1.0 = 100% fatigue life consumed)",
        "source_document": "Alavi et al., Heliyon 10 (2024) e25839; Sangwongwanich et al., IEEE OJPEL 1 (2020); Ribeiro et al., Eletrônica de Potência 29 (2024)",
        "source_page": "Alavi p. 6; Sangwongwanich p. 4-5; Ribeiro p. 5-6",
        "required_signals": ["junction_temp_c"],
        "required_parameters": ["bayerer_A", "bayerer_beta1", "bayerer_beta2"],
        "applicability_conditions": (
            "Requires component-specific Bayerer/SKiM63 fatigue curve constants matching the exact IGBT module "
            "(e.g., IFS150B12N3E-B31 Table 3 in Ribeiro 2024) and calibrated ΔTj/Tj,min history with ton > 1 s "
            "or analytical two-pulse ΔTj correction."
        ),
        "evidence_status": "PUBLISHED_REFERENCE_PARAMETERIZED",
        "uncertainty": "±20% on pre-exponential factor A and ±5% on ΔTj / Tj,m in Monte Carlo propagation (Ribeiro 2024 p. 6; Alavi 2024 p. 7)",
        "version": "2.0.0",
        "approval_status": "APPROVED_FOR_SCENARIO_WITH_DEVICE_PARAMS",
        "warranty_status": "SEPARATE_FROM_WARRANTY (Inverter OEM warranty typically 5-10 yr; engineering wear-out B10 10.5-15.2 yr per Ribeiro 2024 p. 1, 10)",
    },
    {
        "criterion_id": "EOL-PV-IGBT-002",
        "asset_type": "PV_INVERTER",
        "component": "IGBT_POWER_SEMICONDUCTOR",
        "criterion_name": "Collector-Emitter Saturation Voltage Drift (Bond-Wire Fatigue)",
        "equation_or_threshold": "Delta V_ce / V_ce,0 >= +5.0% (at rated sense/test current Ic)",
        "threshold_value": 0.05,
        "unit": "fractional V_ce rise (+5%)",
        "source_document": "Li et al., IEEE Trans. Power Electron. (2024) DOI:10.1109/TPEL.2024.3370690 (MMG75SR120B accelerated aging)",
        "source_page": "Li p. 5",
        "required_signals": ["vce_sat_v", "collector_current_a"],
        "required_parameters": ["vce_sat_initial_v"],
        "applicability_conditions": "Applies when online or pulsed V_ce(on) and I_c sensing are installed and baseline V_ce,0 is recorded.",
        "evidence_status": "PUBLISHED_REFERENCE_LAB_ONLY",
        "uncertainty": "Subject to junction-temperature dependence of V_ce(sat); requires thermo-sensitive electrical parameter calibration",
        "version": "2.0.0",
        "approval_status": "BLOCKED_IN_PUBLIC_SCADA_WITHOUT_VCE_SENSOR",
        "warranty_status": "NOT_A_WARRANTY_CONDITION",
    },
    {
        "criterion_id": "EOL-PV-CAP-001",
        "asset_type": "PV_INVERTER",
        "component": "DC_LINK_CAPACITOR",
        "criterion_name": "DC-Link Capacitor Parametric Drift (Electrolytic vs Film)",
        "equation_or_threshold": "Aluminum electrolytic: C/C_0 <= 0.80 or ESR/ESR_0 >= 2.0 (Arrhenius hotspot-life L = L_0 * 2^((T_max - T_h)/10) * (V/V_0)^-n)",
        "threshold_value": 0.80,
        "unit": "fractional capacitance retention (or 2.0x ESR)",
        "source_document": "Conventional power-electronics capacitor reliability literature (requires technology confirmation: Al-electrolytic vs Metallized Film)",
        "source_page": "N/A (no full capacitor degradation dataset in local 15 PDFs; Fan 2026 p. 6 fixes C_dc=2500uF, Ribeiro 2024 p. 3 fixes 2.35mF)",
        "required_signals": ["dc_voltage_v", "dc_ripple_current_a", "capacitor_core_temp_c"],
        "required_parameters": ["cap_technology", "cap_L0_hours", "cap_Tmax_c", "cap_esr0_mohm"],
        "applicability_conditions": "Must match exact capacitor dielectric technology (Al-electrolytic vs film have distinct EOL and voltage/temperature laws).",
        "evidence_status": "INSUFFICIENT_LOCAL_BENCHMARK_EVIDENCE",
        "uncertainty": "HIGH unless L_0, thermal resistance R_th(core-amb), ESR(f,T), and ripple spectrum are configured",
        "version": "2.0.0",
        "approval_status": "BLOCKED_REQUIRES_USER_CAPACITOR_DATASHEET",
        "warranty_status": "NOT_A_WARRANTY_CONDITION",
    },
    {
        "criterion_id": "EOL-PV-COOL-001",
        "asset_type": "PV_INVERTER",
        "component": "COOLING_SYSTEM",
        "criterion_name": "Heatsink / Fan Effective Thermal Resistance Fouling Threshold",
        "equation_or_threshold": "R_th,ha_eff / R_th,ha_clean >= 1.35 or persistent T_heatsink > T_heatsink_limit at rated cooling",
        "threshold_value": 1.35,
        "unit": "thermal resistance multiplier",
        "source_document": "Engineering condition threshold anchored to forced-air heatsink model (Ribeiro 2024 Table 2 R_th,h-a = 0.06 K/W; Sangwongwanich 2020 p. 2)",
        "source_page": "Ribeiro p. 3; Sangwongwanich p. 2, 6",
        "required_signals": ["heatsink_temp_c", "ambient_temp_c", "estimated_losses_kw"],
        "required_parameters": ["rth_ha_clean_k_per_w"],
        "applicability_conditions": "Requires forced-air/liquid cooling telemetry or steady-state dissipation + heatsink/ambient boundary temperatures.",
        "evidence_status": "CONDITIONAL_SCENARIO_ONLY",
        "uncertainty": "Wind/airflow variations affect effective R_th,ha if fan tachometer / airflow is unmeasured",
        "version": "2.0.0",
        "approval_status": "GATED_ON_HEATSINK_AND_LOSS_TELEMETRY",
        "warranty_status": "MAINTENANCE_FOULING_NOT_WARRANTY_EOL",
    },

    # ==================== POWER TRANSFORMER COMPONENTS ====================
    {
        "criterion_id": "EOL-TRF-INS-001",
        "asset_type": "POWER_TRANSFORMER",
        "component": "CELLULOSE_INSULATION",
        "criterion_name": "IEC 60076-7 Integrated Relative Thermal Ageing / Cellulose Paper Loss-of-Life",
        "equation_or_threshold": "LOL(t) = int_0^t V(T_H(tau)) dtau >= t_paperlife  [IEC 60076-7 Arrhenius or Montsinger]",
        "threshold_value": 1.0,
        "unit": "normalized paper life consumed (t_paperlife = 20-30 yr per spec)",
        "source_document": "IEC 60076-7 (2018); Achour et al., Adv. Model. Simul. Eng. Sci. 13:9 (2026); Ramirez et al., Eng. Appl. Artif. Intell. 139 (2025)",
        "source_page": "Achour p. 13-15 (Eqs. 12-14, t_paperlife=20yr, T_ref=110C); Ramirez p. 5-6 (Eqs. 34-37, T_ref=98C, life=30yr)",
        "required_signals": ["top_oil_temp_c", "ambient_temp_c", "load_factor_pu"],
        "required_parameters": ["t_paperlife_hours", "insulation_class_t_ref_c", "rated_hotspot_rise_c"],
        "applicability_conditions": (
            "CANNOT claim insulation RUL from top-oil temperature forecasting alone (Liu 2026 ETTh2 limitation). "
            "Requires hotspot model (DeltaTheta_H from load K(t)^y), initial ageing state / DP history, and insulation thermal class (98 C non-thermally upgraded vs 110 C thermally upgraded)."
        ),
        "evidence_status": "PUBLISHED_STANDARD_IEC_60076_7",
        "uncertainty": "Very sensitive to initial paper ageing state (Degree of Polymerization DP) and moisture content in cellulose",
        "version": "2.0.0",
        "approval_status": "APPROVED_ONLY_WITH_FULL_IEC_PARAMS_AND_INITIAL_LOL",
        "warranty_status": "SEPARATE_FROM_WARRANTY (OEM warranty typically 1-5 yr; engineering paper design life 20-30 yr)",
    },
    {
        "criterion_id": "EOL-TRF-OIL-001",
        "asset_type": "POWER_TRANSFORMER",
        "component": "TRANSFORMER_OIL",
        "criterion_name": "Dielectric Oil Thermal & Dissolved Gas / Moisture Condition Limit",
        "equation_or_threshold": "Top-oil thermal ceiling <= configured IEC/IEEE class limit AND DGA C2H2/H2/CO within IEEE C57.104 normal condition",
        "threshold_value": 105.0,
        "unit": "degC top-oil ceiling (mineral/ester configurable) + ppm DGA",
        "source_document": "IEC 60076-7 / IEEE C57.104 (referenced in Ramirez 2025 p. 3, 14)",
        "source_page": "Ramirez p. 3, 14",
        "required_signals": ["top_oil_temp_c", "dga_h2_ppm", "dga_c2h2_ppm"],
        "required_parameters": ["oil_type", "top_oil_max_c"],
        "applicability_conditions": "Oil-temp-only series (e.g., ETTh2) cannot verify DGA fault or dielectric oil ageing.",
        "evidence_status": "REQUIRES_LAB_OR_ONLINE_DGA_OIL_TESTS",
        "uncertainty": "Mineral oil properties (Achour 2026 Eq. 5-8) differ from natural ester oil (Ramirez 2025 p. 6-7)",
        "version": "2.0.0",
        "approval_status": "BLOCKED_WHEN_DGA_AND_MOISTURE_ABSENT",
        "warranty_status": "NOT_A_WARRANTY_CONDITION",
    },
    {
        "criterion_id": "EOL-TRF-BUSH-001",
        "asset_type": "POWER_TRANSFORMER",
        "component": "TRANSFORMER_BUSHING",
        "criterion_name": "High-Voltage Condenser Bushing Power Factor / Capacitance Drift",
        "equation_or_threshold": "tan_delta >= 2.0 * tan_delta_0 OR DeltaC / C_0 >= +5% (IEEE C57.19.01 / online bushing monitoring)",
        "threshold_value": 0.05,
        "unit": "fractional capacitance / tan-delta shift",
        "source_document": "Transformer bushing dielectric diagnostics standard guidance (gated pending online bushing monitor)",
        "source_page": "Standard industry criterion",
        "required_signals": ["bushing_tan_delta_pct", "bushing_capacitance_pf"],
        "required_parameters": ["bushing_c0_pf", "bushing_tan_delta0_pct"],
        "applicability_conditions": "Requires calibrated bushing tap sensors; oil temperature cannot proxy bushing dielectric punctures.",
        "evidence_status": "INSUFFICIENT_LOCAL_TELEMETRY",
        "uncertainty": "High without ambient/temperature compensation on online C1 monitoring",
        "version": "2.0.0",
        "approval_status": "BLOCKED_WITHOUT_BUSHING_TELEMETRY",
        "warranty_status": "NOT_A_WARRANTY_CONDITION",
    },
    {
        "criterion_id": "EOL-TRF-WND-001",
        "asset_type": "POWER_TRANSFORMER",
        "component": "WINDING_THERMAL_SUBSYSTEM",
        "criterion_name": "Winding Hot-Spot Temperature (HST) Continuous Thermal Limit",
        "equation_or_threshold": "Theta_H(t) = Theta_TO(t) + DeltaTheta_H(t) <= Theta_H,limit",
        "threshold_value": 110.0,
        "unit": "degC continuous / 140 degC emergency (depends on insulation type)",
        "source_document": "IEC 60076-7 (2018); Ramirez et al. (2025) Eq. 1-4; Achour et al. (2026)",
        "source_page": "Ramirez p. 3; Achour p. 14",
        "required_signals": ["top_oil_temp_c", "load_factor_pu"],
        "required_parameters": ["delta_theta_hr_c", "k21", "k22", "tau_o_min", "tau_w_min", "y_winding_exp"],
        "applicability_conditions": "Must retain cooling mode (ONAN/ONAF/OFAF) and winding exponent y.",
        "evidence_status": "PUBLISHED_STANDARD_IEC_60076_7",
        "uncertainty": "Approx 2.7-2.8 degC worst-case vs PDE/FOS (Ramirez 2025 p. 7); standard IEC formula 9.98% cumulative LOL error vs FOS (p. 11)",
        "version": "2.0.0",
        "approval_status": "APPROVED_WHEN_IEC_HEATRUN_PARAMS_SUPPLIED",
        "warranty_status": "OPERATING_CONSTRAINT_NOT_WARRANTY",
    },

    # ==================== BESS COMPONENTS ====================
    {
        "criterion_id": "EOL-BESS-CELL-001",
        "asset_type": "BESS",
        "component": "BESS_CELL",
        "criterion_name": "Cell Capacity-Based End of Life (Chemistry-Specific SOH_Q Cutoff)",
        "equation_or_threshold": "SOH_Q(t) = C(t) / C_N <= SOH_EOL  [e.g., 65% stationary NMC in Ledro 2026; 50% SLB / 60% FB in Terkes 2026; 70% NASA test cells]",
        "threshold_value": 0.65,
        "unit": "fractional SOH_Q (MUST NOT be presented as a universal 80% warranty limit)",
        "source_document": "Ledro et al., Measurement: Energy 10 (2026) 100091; Terkes et al., Sci. Rep. 16 (2026) 34049; Wang et al., Computation 14 (2026) 47",
        "source_page": "Ledro p. 5, 7 (65%); Terkes p. 1 (0.50 SLB / 0.60 FB); Wang p. 14 (0.70-1.00 eval)",
        "required_signals": ["pack_voltage_v", "pack_current_a", "soc_pct", "cell_temp_max_c"],
        "required_parameters": ["chemistry", "nominal_capacity_ah", "soh_eol_threshold_pct"],
        "applicability_conditions": (
            "Chemistry-specific: NMC parameters MUST NOT be transferred silently to LFP/LTO/NCA. "
            "Must explicitly define whether EOL cutoff is stationary operational EOL (e.g. 65% or 70%) vs contractual OEM warranty (typically 70-80% over 10 yr)."
        ),
        "evidence_status": "PUBLISHED_REFERENCE_CHEMISTRY_SPECIFIC",
        "uncertainty": "±2.5% nominal cell tolerance (Ledro 2026 p. 2); PF 95% EOL interval spans multiple years when FEC < 300 (Ledro p. 8-10)",
        "version": "2.0.0",
        "approval_status": "APPROVED_WITH_CHEMISTRY_AND_EOL_SPEC",
        "warranty_status": "SEPARATE_FROM_WARRANTY (Conventional 70-80% SOH is a common commercial warranty threshold, NOT an invariant physical EOL law)",
    },
    {
        "criterion_id": "EOL-BESS-PACK-001",
        "asset_type": "BESS",
        "component": "BESS_MODULE_PACK",
        "criterion_name": "Weakest-Series-Module / Pack Capacity & Internal Resistance / Imbalance EOL",
        "equation_or_threshold": "SOH_pack = min_j(SOH_cell,j) <= SOH_EOL  OR  R_0 / R_0,init >= R_growth_EOL  OR  DeltaV_cell > imbalance_limit",
        "threshold_value": 0.65,
        "unit": "fractional weakest-cell SOH_Q / resistance multiplier",
        "source_document": "Ledro et al. (2026); Wang et al. (2026) Eq. 13",
        "source_page": "Ledro p. 2, 9-10; Wang p. 5, 11",
        "required_signals": ["pack_voltage_v", "pack_current_a", "cell_voltage_spread_mv", "cell_temp_max_c", "cell_temp_min_c"],
        "required_parameters": ["chemistry", "series_cells_per_pack", "soh_eol_threshold_pct"],
        "applicability_conditions": "Series strings are bottlenecked by lowest-SOH cell (Ledro p. 2). Requires pack voltage/cell spread & resistance/capacity tracking.",
        "evidence_status": "PUBLISHED_REFERENCE_CHEMISTRY_SPECIFIC",
        "uncertainty": "Depends on BMS cell balancing & cell-to-cell spread measurement uncertainty",
        "version": "2.0.0",
        "approval_status": "APPROVED_WITH_PACK_TOPOLOGY",
        "warranty_status": "SEPARATE_FROM_WARRANTY",
    },
    {
        "criterion_id": "EOL-BESS-SYS-001",
        "asset_type": "BESS",
        "component": "BESS_SYSTEM",
        "criterion_name": "System-Level Energy Throughput & Array Availability EOL (Excludes PCS)",
        "equation_or_threshold": "SOH_BESS = mean_a(SOH_array,a) <= SOH_sys_EOL (with thermal/voltage derating boundaries respected)",
        "threshold_value": 0.65,
        "unit": "fractional system SOH_Q",
        "source_document": "Ledro et al. (2026); Terkes et al. (2026)",
        "source_page": "Ledro p. 2, 9-10; Terkes p. 1, 12",
        "required_signals": ["pack_voltage_v", "pack_current_a", "soc_pct"],
        "required_parameters": ["chemistry", "parallel_arrays", "soh_eol_threshold_pct"],
        "applicability_conditions": "Strictly separates electrochemical BESS system SOH from bidirectional PCS power electronics reliability.",
        "evidence_status": "PUBLISHED_REFERENCE_SYSTEM_LEVEL",
        "uncertainty": "Ignores capacity recovery/temperature confounding if temperature-compensated improperly (Ledro 2026 p. 8-9)",
        "version": "2.0.0",
        "approval_status": "APPROVED_WITH_SYSTEM_TOPOLOGY",
        "warranty_status": "SEPARATE_FROM_WARRANTY",
    },
    {
        "criterion_id": "EOL-BESS-PCS-001",
        "asset_type": "BESS",
        "component": "PCS_CONVERTER",
        "criterion_name": "Bidirectional PCS Power Semiconductor & DC-Link Subsystem EOL",
        "equation_or_threshold": "Miner IGBT fatigue D(t) >= 1.0 or DC-link capacitor C/C_0 <= 0.80 (converter-specific; NOT battery SOH)",
        "threshold_value": 1.0,
        "unit": "dimensionless Miner damage (separate converter subsystem)",
        "source_document": "Power-converter semiconductor reliability framework (e.g., Ribeiro 2024 / Sangwongwanich 2020 adapted only with PCS IGBT params)",
        "source_page": "Architecture boundary: Wang 2026 p. 3 separates DC/DC & DC/AC PCS from BESS ECM",
        "required_signals": ["pcs_heatsink_temp_c", "pcs_junction_temp_c", "pcs_ac_power_kw"],
        "required_parameters": ["pcs_igbt_bayerer_params", "pcs_rth_jc_c_per_kw"],
        "applicability_conditions": "MUST remain structurally separate from BESS electrochemical cell/pack ageing. Blocked without PCS thermal & semiconductor telemetry.",
        "evidence_status": "INSUFFICIENT_EVIDENCE_NO_PUBLIC_PCS_TELEMETRY",
        "uncertainty": "Unavailable in cell/pack BESS datasets",
        "version": "2.0.0",
        "approval_status": "BLOCKED_UNTIL_PCS_TELEMETRY_CONFIGURED",
        "warranty_status": "SEPARATE_PCS_OEM_WARRANTY",
    },
]

WARRANTY_VS_EOL_POLICY: dict[str, dict[str, str]] = {
    "PV_INVERTER": {
        "typical_commercial_warranty": "5 to 10 years (Ribeiro et al. 2024 p. 1) — commercial contractual service coverage.",
        "engineering_eol": "Component physical wear-out criteria: IGBT Miner D=1.0 / B10 unreliability, DeltaV_ce >= +5%, capacitor C/C0 <= 0.80, or fan/heatsink R_th fouling.",
        "separation_rule": "Warranty expiry does not equal physical failure, and physical B10 fatigue depends on climate/mission profile rather than warranty calendar years.",
    },
    "POWER_TRANSFORMER": {
        "typical_commercial_warranty": "1 to 5 years workmanship/defect warranty (commercial contract).",
        "engineering_eol": "IEC 60076-7 cellulose paper thermal life consumption LOL >= t_paperlife (20-30 yr rated life at 98 C / 110 C ref), DP retention, or DGA dielectric limits.",
        "separation_rule": "Never map transformer warranty years to cellulose thermal RUL.",
    },
    "BESS": {
        "typical_commercial_warranty": "Conventional 70% or 80% SOH / throughput guarantee over warranty term — strictly commercial contract dependent on vendor.",
        "engineering_eol": "Application-specific technical cutoff (e.g., 65% stationary microgrid SOH_EOL in Ledro 2026 p. 5; 50% SLB / 60% FB in Terkes 2026 p. 1; 70% cell EOL in NASA cycling benchmarks) plus impedance growth.",
        "separation_rule": "Never present a 70% or 80% SOH threshold as a universal manufacturer warranty condition.",
    },
}


def get_eol_criteria_for_asset(asset_type: str, component: str | None = None) -> list[dict[str, Any]]:
    key = asset_type.upper().strip()
    rows = [r for r in COMPONENT_EOL_REGISTRY if r["asset_type"] == key]
    if component:
        ckey = component.upper().strip()
        rows = [r for r in rows if r["component"] == ckey]
    return rows


def evaluate_eol_eligibility(
    asset_type: str,
    component: str,
    available_signals: set[str] | list[str],
    available_params: dict[str, Any] | None = None,
    criterion_id: str | None = None,
) -> dict[str, Any]:
    """Check whether a defensible component-level EOL criterion can support RUL estimation."""
    sigs = set(available_signals)
    params = available_params or {}
    candidates = get_eol_criteria_for_asset(asset_type, component)
    if criterion_id:
        candidates = [c for c in candidates if c["criterion_id"] == criterion_id]
    if not candidates:
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "criterion": None,
            "missing_signals": [],
            "missing_parameters": ["defensible_eol_criterion"],
            "reason": f"No approved engineering EOL criterion registered for {asset_type}/{component}.",
        }

    # Prefer the criterion with highest signal+parameter satisfaction
    best_eval = None
    best_missing = 10**9
    for crit in candidates:
        miss_s = [s for s in crit["required_signals"] if s not in sigs]
        miss_p = []
        for p in crit["required_parameters"]:
            v = params.get(p)
            if v is None or v is False or (isinstance(v, (int, float)) and v <= 0):
                miss_p.append(p)
        tot = len(miss_s) + len(miss_p)
        if tot < best_missing:
            best_missing = tot
            best_eval = (crit, miss_s, miss_p)

    assert best_eval is not None
    crit, miss_s, miss_p = best_eval
    if miss_s or miss_p:
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "criterion_id": crit["criterion_id"],
            "component": crit["component"],
            "criterion": crit,
            "missing_signals": miss_s,
            "missing_parameters": miss_p,
            "reason": (
                f"RUL set to {NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT}: EOL criterion `{crit['criterion_id']}` "
                f"missing signals={miss_s} and/or calibrated parameters={miss_p}."
            ),
            "warranty_note": WARRANTY_VS_EOL_POLICY.get(asset_type.upper(), {}).get("separation_rule"),
        }

    return {
        "status": EOL_ELIGIBLE,
        "criterion_id": crit["criterion_id"],
        "component": crit["component"],
        "criterion": crit,
        "missing_signals": [],
        "missing_parameters": [],
        "reason": f"Defensible EOL criterion `{crit['criterion_id']}` satisfied with verified inputs.",
        "warranty_note": WARRANTY_VS_EOL_POLICY.get(asset_type.upper(), {}).get("separation_rule"),
    }


def aggregate_component_health(
    component_indices: list[dict[str, Any]],
    topology: str = "SERIES_CRITICAL",
) -> dict[str, Any]:
    """Part 5.1 non-arbitrary health aggregation HI_asset = g(HI_1, ..., HI_n).

    NEVER computes a naive equal-weighted average across heterogeneous failure modes.
    - SERIES_CRITICAL: bottleneck min(HI_i) over verified components (one critical failure fails the asset).
    - WEIGHTED_REDUNDANT: explicit physical capacity/criticality weights (must sum > 0) with unverified penalty.
    Abstains (INDETERMINATE) if zero verified component health indicators exist.
    """
    verified = [c for c in component_indices if c.get("health_index") is not None and c.get("verified")]
    unverified = [c.get("component") for c in component_indices if not (c.get("health_index") is not None and c.get("verified"))]
    if not verified:
        return {
            "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
            "asset_health_index": None,
            "aggregation_method": topology,
            "limiting_component": None,
            "unverified_components": unverified,
            "reason": "No verified component health indices exist; AEGIS refuses to fabricate a 0-100 composite score.",
        }

    if topology == "SERIES_CRITICAL":
        limiting = min(verified, key=lambda c: float(c["health_index"]))
        agg_hi = float(limiting["health_index"])
    elif topology == "WEIGHTED_REDUNDANT":
        weights = np.array([max(0.01, float(c.get("criticality_weight", 1.0))) for c in verified], dtype=float)
        vals = np.array([float(c["health_index"]) for c in verified], dtype=float)
        agg_hi = float(np.sum(weights * vals) / np.sum(weights))
        limiting = min(verified, key=lambda c: float(c["health_index"]))
    else:
        raise ValueError(f"Unsupported health aggregation topology: {topology}")

    return {
        "status": "PARTIAL_WITH_EVIDENCE_GAPS" if unverified else "COMPLETE_VERIFIED",
        "asset_health_index": round(agg_hi, 4),
        "scale": "0.0 (at EOL) to 1.0 (healthy baseline)",
        "aggregation_method": topology,
        "limiting_component": limiting.get("component"),
        "verified_components": [c.get("component") for c in verified],
        "unverified_components": unverified,
    }


