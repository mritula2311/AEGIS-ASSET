"""Gate 1: Machine-Readable Multi-Asset Engineering Knowledge Graph & Relationship Registry.

Implements the causal engineering hierarchy required by Part 1.2:
  Asset -> Subsystem -> Component -> Operating Variables -> Physical Stress ->
  Degradation Mechanism -> Health Indicator -> EOL Criterion -> RUL

Every relationship records:
- source_reference
- asset_and_component
- input_variables (with units)
- mathematical_relationship
- assumptions
- parameter_requirements
- operating_validity_range
- uncertainty
- data_availability_requirements
- validation_status
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

KNOWLEDGE_GRAPH_VERSION = "2.0.0"


ENGINEERING_RELATIONSHIP_GRAPH: dict[str, Any] = {
    "version": KNOWLEDGE_GRAPH_VERSION,
    "causal_invariant": "No edge is included merely from signal correlation; every edge requires a physical or standard mathematical basis.",
    "assets": {
        "PV_INVERTER": {
            "purpose": "Converts variable DC photovoltaic array power into grid-synchronized AC active/reactive power subject to thermal, voltage, current, and grid-code limits.",
            "subsystems": [
                {
                    "subsystem_id": "PV-SUB-SEMICONDUCTOR",
                    "name": "Power Semiconductor Conversion Stage",
                    "components": [
                        {
                            "component_id": "PV-COMP-IGBT",
                            "component_name": "IGBT Power Module / Semiconductor Switches (topology & technology dependent)",
                            "relevant_for_rul": True,
                            "operating_variables": [
                                {"name": "dc_voltage_v", "unit": "V", "observability": "MEASURED_WHEN_DC_SENSING_INSTALLED"},
                                {"name": "dc_current_a", "unit": "A", "observability": "MEASURED_WHEN_DC_SENSING_INSTALLED"},
                                {"name": "ac_current_a", "unit": "A", "observability": "MEASURED_WHEN_AC_CURR_INSTALLED"},
                                {"name": "switching_frequency_hz", "unit": "Hz", "observability": "CONFIGURATION_PARAMETER"},
                                {"name": "heatsink_temp_c", "unit": "°C", "observability": "MEASURED_WHEN_NTC_PRESENT"},
                                {"name": "ambient_temp_c", "unit": "°C", "observability": "MEASURED_PUBLIC"},
                            ],
                            "physical_stress": "Conduction & switching power losses P_tot(t) heat silicon/SiC die through junction-to-case & heatsink thermal impedance, generating mean temperature T_j,m and cyclic swings ΔT_j across coefficient-of-thermal-expansion (CTE) mismatched aluminum bond wires and solder layers.",
                            "degradation_mechanisms": ["Bond-wire heel cracking & lift-off", "Chip-to-substrate / baseplate solder fatigue & delamination", "Thermal-runaway R_th(j-c) increase"],
                            "health_indicators": ["Delta V_ce(sat) drift (%)", "Effective R_th(j-c) rise", "Extracted Rainflow thermal cycle spectrum (ΔT_j, T_jm, t_on)"],
                            "eol_criterion_id": "EOL-PV-IGBT-001 / EOL-PV-IGBT-002",
                            "rul_pathway": "Miner cumulative damage D(t)=sum(n_k/N_f,k) -> RUL via Monte-Carlo mission-profile damage extrapolation (B10 system unreliability U_sys = 1 - (1 - U_igbt)^m)",
                            "causal_edges": [
                                {
                                    "edge_id": "PV-E1",
                                    "relationship": "Electrical operating state -> Semiconductor Conduction & Switching Losses",
                                    "source_reference": "Sangwongwanich et al. (2020) IEEE OJPEL Eq. (1) [p. 3]; Ribeiro et al. (2024) Eq. (1) [p. 3]",
                                    "asset_and_component": "PV_INVERTER / IGBT_POWER_SEMICONDUCTOR",
                                    "input_variables": ["i_c_rms_a", "i_c_avg_a", "v_dc_v", "f_sw_hz"],
                                    "units": {"i_c": "A", "v_dc": "V", "f_sw": "Hz", "P_con": "W", "P_sw": "W"},
                                    "mathematical_relationship": "P_con = V_ce0*I_c,avg + R_ce*I_c,rms^2; P_sw = f_sw*(E_on+E_off)*(I_c,rms/I_ref)*(V_dc/V_ref)",
                                    "assumptions": ["Valid semiconductor datasheet curves at operating Tj", "Total P_dc - P_ac losses MUST NOT be substituted for IGBT loss"],
                                    "parameter_requirements": ["vce0_v", "rce_ohm", "e_on_j", "e_off_j", "f_sw_hz", "i_ref_a", "v_ref_v"],
                                    "operating_validity_range": "Within rated blocking voltage & collector current",
                                    "uncertainty": "Subject to junction-temperature dependence of V_ce0, R_ce, E_on, E_off",
                                    "data_availability_requirements": "High-rate current/DC voltage or verified 3D lookup table; ABSENT in Zenodo 17775544",
                                    "validation_status": "VERIFIED_UNIT_ONLY",
                                },
                                {
                                    "edge_id": "PV-E2",
                                    "relationship": "Semiconductor Loss & Boundary Temp -> Junction Temperature (Steady & Transient RC)",
                                    "source_reference": "Sangwongwanich et al. (2020) Eq. (2) [p. 4]; Alavi et al. (2024) [p. 5]; Ribeiro et al. (2024) Eq. (2),(10) [p. 3,5]",
                                    "asset_and_component": "PV_INVERTER / IGBT_POWER_SEMICONDUCTOR",
                                    "input_variables": ["p_total_switch_w", "heatsink_temp_c", "ambient_temp_c"],
                                    "units": {"P_loss": "W", "T_j": "°C", "R_th": "K/W", "C_th": "J/K"},
                                    "mathematical_relationship": "C_i dT_i/dt = P_i(t) - sum_j (T_i - T_j)/R_ij (Backward-Euler Cauer/Foster ladder)",
                                    "assumptions": ["Calibrated Foster/Cauer RC stages matching physical cooling hardware", "Requires distinction between measured Tj, physics Tj, ML Tj, and synthetic Tj"],
                                    "parameter_requirements": ["r_nodes_k_per_w", "c_nodes_j_per_k", "n_switches_shared_heatsink"],
                                    "operating_validity_range": "Intact TIM and active cooling within rated airflow",
                                    "uncertainty": "Coarse 5-min sampling misses 50/60 Hz fundamental ΔTj unless analytical two-pulse term (Ribeiro Eq. 10) is included",
                                    "data_availability_requirements": "Measured heatsink_temp_c and datasheet RC network; synthetic proxy only in synthetic_pv_benchmark",
                                    "validation_status": "VERIFIED_UNIT_ONLY",
                                },
                                {
                                    "edge_id": "PV-E3",
                                    "relationship": "Junction Temperature Cycles -> Fatigue Damage & Series System RUL",
                                    "source_reference": "Ribeiro et al. (2024) Eq. (11)-(14) Table 3 [p. 5-6]; Alavi et al. (2024) Eq. (1)-(5) [p. 6-8]; Li et al. (2024) [p. 5]",
                                    "asset_and_component": "PV_INVERTER / IGBT_POWER_SEMICONDUCTOR",
                                    "input_variables": ["junction_temp_c"],
                                    "units": {"DeltaT_j": "K", "T_jmin": "°C", "t_on": "s", "N_f": "cycles", "D": "dimless"},
                                    "mathematical_relationship": "N_f = A*(DeltaT_j)^beta1 * exp(beta2/(T_jmin+273.15)) * t_on^beta3 * I_B^beta4 * V_C^beta5 * D^beta6; D = sum(n_k/N_f,k)",
                                    "assumptions": ["Component-specific Bayerer/SKiM63 parameters only (never borrow Si IGBT constants for SiC/GaN)", "Miner linear damage rule D_EOL=1.0"],
                                    "parameter_requirements": ["bayerer_A", "bayerer_beta1", "bayerer_beta2", "series_switch_count"],
                                    "operating_validity_range": "Bayerer Table 3 bounds: 45K <= DeltaTj <= 150K, 20C <= Tjm <= 120C, 1s <= ton <= 15s",
                                    "uncertainty": "±20% (3-sigma) on A and ±5% on ΔTj/Tjm -> multi-year B10 uncertainty interval",
                                    "data_availability_requirements": "Continuous Tj history + exact module fatigue constants; NOT_TESTABLE in Zenodo 17775544",
                                    "validation_status": "VERIFIED_UNIT_ONLY",
                                },
                            ],
                        },
                        {
                            "component_id": "PV-COMP-GATEDRIVE",
                            "component_name": "Gate-Drive Circuitry & Auxiliary Bias Supply",
                            "relevant_for_rul": False,
                            "operating_variables": [{"name": "gate_voltage_v", "unit": "V", "observability": "UNMEASURED_IN_PUBLIC_SCADA"}],
                            "physical_stress": "Gate oxide thermal/voltage stress, optocoupler CTR decay, local PCB ambient temperature.",
                            "degradation_mechanisms": ["Gate threshold shift", "Optocoupler/driver turn-on delay drift"],
                            "health_indicators": ["Turn-on/off edge latency", "V_ge clamp health"],
                            "eol_criterion_id": "UNCONFIGURED_REQUIRES_DEDICATED_TELEMETRY",
                            "rul_pathway": "NO_PUBLIC_DATASET_OR_VALIDATED_MODEL",
                            "causal_edges": [],
                        },
                    ],
                },
                {
                    "subsystem_id": "PV-SUB-DCLINK",
                    "name": "DC Input & DC-Link Subsystem",
                    "components": [
                        {
                            "component_id": "PV-COMP-CAPACITOR",
                            "component_name": "DC-Link Capacitor Bank (Al-Electrolytic vs Metallized Polypropylene Film)",
                            "relevant_for_rul": True,
                            "operating_variables": [
                                {"name": "dc_voltage_v", "unit": "V", "observability": "MEASURED_WHEN_DC_SENSING_INSTALLED"},
                                {"name": "dc_ripple_current_a", "unit": "A", "observability": "UNMEASURED_IN_5MIN_SCADA"},
                                {"name": "capacitor_core_temp_c", "unit": "°C", "observability": "UNMEASURED_IN_PUBLIC_SCADA"},
                            ],
                            "physical_stress": "Internal Joule self-heating I_ripple^2 * ESR(f, T) + ambient heat + DC voltage polarization stress -> electrolyte evaporation (Al-elec) or self-healing metallization erosion (film).",
                            "degradation_mechanisms": ["Electrolyte dry-out -> ESR rise & C drop", "Dielectric film self-healing capacitance loss"],
                            "health_indicators": ["Normalized capacitance C/C_0", "Normalized ESR/ESR_0", "DC-link voltage ripple amplitude"],
                            "eol_criterion_id": "EOL-PV-CAP-001",
                            "rul_pathway": "Technology-specific Arrhenius + voltage stress: L_eff = L_0 * E[2^((T_core - T_max)/10) * (V_dc/V_rated)^n_V]^-1",
                            "causal_edges": [
                                {
                                    "edge_id": "PV-E4",
                                    "relationship": "Core Temperature & DC Voltage Stress -> Capacitor Life Consumption",
                                    "source_reference": "Power electronics capacitor reliability law (strictly technology-gated in engineering/inverter.py)",
                                    "asset_and_component": "PV_INVERTER / DC_LINK_CAPACITOR",
                                    "input_variables": ["capacitor_core_temp_c", "dc_voltage_v"],
                                    "units": {"T_core": "°C", "V_dc": "V", "L_0": "hours"},
                                    "mathematical_relationship": "L_eff = L_0 / mean(2^((T_h - T_max)/10) * (V_dc/V_rated)^n_v)",
                                    "assumptions": ["Technology (Al-electrolytic n_v~3 vs Film n_v~7) must match installed capacitor bank", "Ripple current heating included in T_core"],
                                    "parameter_requirements": ["cap_technology", "cap_L0_hours", "cap_Tmax_c", "cap_v_rated_v"],
                                    "operating_validity_range": "V_dc <= 1.2 * V_rated, T_core <= T_max",
                                    "uncertainty": "High when core temp is approximated from ambient without ripple spectrum",
                                    "data_availability_requirements": "Requires capacitor datasheet + T_core + V_dc; INSUFFICIENT_EVIDENCE on public SCADA",
                                    "validation_status": "VERIFIED_UNIT_ONLY",
                                }
                            ],
                        }
                    ],
                },
                {
                    "subsystem_id": "PV-SUB-COOLING",
                    "name": "Heat Sink & Cooling Management Subsystem",
                    "components": [
                        {
                            "component_id": "PV-COMP-FAN",
                            "component_name": "Forced-Air Cooling Fans, Air Filters & Heatsink Fins",
                            "relevant_for_rul": True,
                            "operating_variables": [
                                {"name": "heatsink_temp_c", "unit": "°C", "observability": "MEASURED_WHEN_NTC_PRESENT"},
                                {"name": "ambient_temp_c", "unit": "°C", "observability": "MEASURED_PUBLIC"},
                                {"name": "cooling_condition", "unit": "RPM/state", "observability": "REQUIRES_TACHOMETER"},
                            ],
                            "physical_stress": "Bearing grease wear, dust fouling reducing convective airflow, increasing effective R_th(h-a) and triggering earlier thermal derating.",
                            "degradation_mechanisms": ["Fan bearing wear / speed drop", "Filter clogging / heatsink fin fouling"],
                            "health_indicators": ["Effective R_th,ha = (T_hs - T_amb)/P_loss", "Fan current/RPM residual"],
                            "eol_criterion_id": "EOL-PV-COOL-001",
                            "rul_pathway": "Condition-based fouling/R_th threshold; separates cooling fault from electrical IGBT failure.",
                            "causal_edges": [],
                        }
                    ],
                },
                {
                    "subsystem_id": "PV-SUB-AC",
                    "name": "AC Output Stage, LCL Filters & Protection Control",
                    "components": [
                        {
                            "component_id": "PV-COMP-FILTER-CTRL",
                            "component_name": "LCL Filter Inductors, Grid Relays & Derating Firmware",
                            "relevant_for_rul": False,
                            "operating_variables": [
                                {"name": "ac_power_kw", "unit": "kW", "observability": "MEASURED_PUBLIC"},
                                {"name": "ac_voltage_v", "unit": "V", "observability": "MEASURED_WHEN_AC_VOLT_PRESENT"},
                                {"name": "power_factor", "unit": "—", "observability": "MEASURED_WHEN_REACTIVE_PRESENT"},
                                {"name": "irradiance_wm2", "unit": "W/m²", "observability": "MEASURED_PUBLIC"},
                            ],
                            "physical_stress": "Grid voltage/frequency disturbances, Q-priority Volt-VAR dispatch, current ceilings P^2+Q^2 <= S^2, thermal foldback firmware limits.",
                            "degradation_mechanisms": ["Temporary firmware curtailment/derating vs AC relay contact wear"],
                            "health_indicators": ["Normalized power deficit D(t) = 1 - P_ac / P_expected_comparable", "Available capability ceiling P_available(t)"],
                            "eol_criterion_id": "OPERATING_CONSTRAINT_CAPABILITY_NOT_PHYSICAL_EOL",
                            "rul_pathway": "Temporary capability derating P_available(t) kept strictly separate from cumulative fatigue ageing.",
                            "causal_edges": [
                                {
                                    "edge_id": "PV-E5",
                                    "relationship": "Irradiance & Cell Temp -> Comparable PV Array Power Baseline & Electrical Limits",
                                    "source_reference": "PV array performance physics (NOCT + gamma_p) + Apparent power P^2+Q^2 <= S^2",
                                    "asset_and_component": "PV_INVERTER / AC_OUTPUT_STAGE",
                                    "input_variables": ["irradiance_wm2", "ambient_temp_c", "rack_area_m2", "ac_power_kw"],
                                    "units": {"G": "W/m²", "T_a": "°C", "P": "kW", "S": "kVA"},
                                    "mathematical_relationship": "P_base = (G/1000)*A*eta*[1+gamma*(T_cell-25)]*0.96; P^2 + Q^2 <= (sqrt(3)*V_LL*I_L)^2",
                                    "assumptions": ["Comparable daytime G above min_expected_power_kw floor", "No unrecorded shading/soiling unless residual persists"],
                                    "parameter_requirements": ["rack_area_m2", "rated_power_kw"],
                                    "operating_validity_range": "0 <= G <= 1400 W/m²",
                                    "uncertainty": "Quantified via Monte-Carlo & Hybrid Residual LOIO MAE (0.6259 kW on Zenodo 17775544)",
                                    "data_availability_requirements": "Satisfied in Zenodo 17775544 (67,096 5-min rows, INV-1..3)",
                                    "validation_status": "EXPERIMENTALLY_VALIDATED",
                                }
                            ],
                        }
                    ],
                },
            ],
        },
        "POWER_TRANSFORMER": {
            "purpose": "Transfers electrical energy across voltage levels via magnetic induction inside an oil-immersed (mineral or ester) cellulose-insulated core-and-winding assembly.",
            "subsystems": [
                {
                    "subsystem_id": "TRF-SUB-THERMAL",
                    "name": "Core, Windings & Cooling Thermal Network",
                    "components": [
                        {
                            "component_id": "TRF-COMP-WINDING",
                            "component_name": "HV/LV Copper Windings & Hot-Spot Thermal Zone",
                            "relevant_for_rul": True,
                            "operating_variables": [
                                {"name": "load_factor_pu", "unit": "p.u.", "observability": "REQUIRES_LOAD_CURRENT_AND_KVA"},
                                {"name": "ambient_temp_c", "unit": "°C", "observability": "REQUIRES_AMBIENT_SENSOR"},
                                {"name": "top_oil_temp_c", "unit": "°C", "observability": "MEASURED_PUBLIC_IN_ETTH2"},
                                {"name": "winding_hotspot_temp_c", "unit": "°C", "observability": "FIBER_OPTIC_RARE"},
                            ],
                            "physical_stress": "Ohmic I^2*R + eddy/stray load losses K(t)^2 plus core no-load losses raise top-oil temperature Θ_TO and winding gradient ΔΘ_H.",
                            "degradation_mechanisms": ["Localized hot-spot thermal acceleration", "Short-circuit electro-mechanical winding deformation"],
                            "health_indicators": ["IEC 60076-7 Hot-Spot Temp Θ_H(t)", "Top-oil rise vs nameplate expected rise"],
                            "eol_criterion_id": "EOL-TRF-WND-001",
                            "rul_pathway": "Drives cellulose insulation chemical ageing rate V(T_H); winding temperature itself is stress input, not standalone RUL.",
                            "causal_edges": [
                                {
                                    "edge_id": "TRF-E1",
                                    "relationship": "Load Factor & Ambient Temp -> Dynamic Top-Oil & Winding Hot-Spot Temp",
                                    "source_reference": "IEC 60076-7 (2018); Ramirez et al. (2025) EAAI Eqs. (1)-(4), Table 1 [p. 3,7]",
                                    "asset_and_component": "POWER_TRANSFORMER / WINDING_THERMAL_SUBSYSTEM",
                                    "input_variables": ["load_factor_pu", "ambient_temp_c", "top_oil_temp_c"],
                                    "units": {"K": "p.u.", "Theta_TO": "°C", "Theta_H": "°C", "tau": "min"},
                                    "mathematical_relationship": "Theta_H = Theta_TO + dH1 - dH2; k22*tau_w*d(dH1)/dt = k21*dH_R*K^y - dH1",
                                    "assumptions": ["Valid cooling mode exponents (x, y) & heat-run constants; NEVER mix IEC and IEEE constants implicitly"],
                                    "parameter_requirements": ["delta_theta_hr_c", "k21", "k22", "tau_o_min", "tau_w_min", "y_winding_exp", "cooling_mode"],
                                    "operating_validity_range": "Steady/dynamic loading up to IEC emergency limits",
                                    "uncertainty": "Ramirez (2025) reports ~2.7-2.8 C worst-case vs PDE/FOS and 9.98% cumulative LOL diff [p. 7,11]",
                                    "data_availability_requirements": "Requires load factor K(t) + ambient Ta + heat-run specs (ETTh2 lacks Ta & heat-run constants)",
                                    "validation_status": "VERIFIED_UNIT_ONLY",
                                }
                            ],
                        }
                    ],
                },
                {
                    "subsystem_id": "TRF-SUB-INSULATION",
                    "name": "Cellulose Paper & Insulating Oil System",
                    "components": [
                        {
                            "component_id": "TRF-COMP-PAPER",
                            "component_name": "Cellulose Kraft / Thermally Upgraded Insulation Paper",
                            "relevant_for_rul": True,
                            "operating_variables": [
                                {"name": "winding_hotspot_temp_c", "unit": "°C", "observability": "DERIVED_FROM_IEC_THERMAL"},
                                {"name": "oil_moisture_ppm", "unit": "ppm", "observability": "LAB_SAMPLE_OR_ONLINE_PROBE"},
                                {"name": "furan_2fal_ppm", "unit": "ppm", "observability": "OFFLINE_LAB_ONLY"},
                            ],
                            "physical_stress": "Thermal hydrolysis, oxidation & pyrolysis break glycosidic cellulose bonds, reducing Degree of Polymerization (DP) and tensile strength.",
                            "degradation_mechanisms": ["Irreversible cellulose chain scission (DP drop from ~1000 to <= 200)", "Moisture & acidity autocatalysis"],
                            "health_indicators": ["IEC relative ageing rate V(T_H)", "Cumulative Loss-of-Life LOL(t)", "2-FAL furan / CO2:CO ratio / DP estimate"],
                            "eol_criterion_id": "EOL-TRF-INS-001",
                            "rul_pathway": "LOL(t) = int V(T_H) dt against t_paperlife (REQUIRES initial LOL/DP state, moisture context & K(t) scenario — blocked from oil temp alone!)",
                            "causal_edges": [
                                {
                                    "edge_id": "TRF-E2",
                                    "relationship": "Absolute Kelvin Hot-Spot Temp -> Arrhenius Relative Ageing Rate & Loss-of-Life",
                                    "source_reference": "IEC 60076-7 (2018); Achour et al. (2026) AMSES Eqs. (12)-(14) [p. 14-15]; Ramirez (2025) Eq. (34) [p. 5]",
                                    "asset_and_component": "POWER_TRANSFORMER / CELLULOSE_INSULATION",
                                    "input_variables": ["winding_hotspot_temp_c"],
                                    "units": {"T_H": "K (T_C + 273.15)", "V": "dimless", "LOL": "equiv_hours"},
                                    "mathematical_relationship": "V(T_H) = exp(15000/(110+273.15) - 15000/(T_H+273.15)) [thermally upgraded] OR 2^((T_H-98)/6)",
                                    "assumptions": ["Dry, oxygen-free reference oil assumption unless moisture/acidity multiplier known", "MUST convert temperatures to Kelvin"],
                                    "parameter_requirements": ["insulation_type", "t_paperlife_hours", "initial_lol_hours"],
                                    "operating_validity_range": "Physical oil/paper domain (< emergency pyrolysis 160 C)",
                                    "uncertainty": "High without initial DP/furans or water-in-paper equilibrium",
                                    "data_availability_requirements": "NOT_TESTABLE on ETTh2 (oil temperature + loads only, zero failure/DP/DGA labels)",
                                    "validation_status": "NOT_TESTABLE",
                                }
                            ],
                        },
                        {
                            "component_id": "TRF-COMP-OIL-DGA",
                            "component_name": "Dielectric Oil, Bushings & On-Load Tap Changer (OLTC)",
                            "relevant_for_rul": False,
                            "operating_variables": [
                                {"name": "dga_h2_ppm", "unit": "ppm", "observability": "REQUIRES_DGA_LAB_OR_ONLINE"},
                                {"name": "dga_c2h2_ppm", "unit": "ppm", "observability": "REQUIRES_DGA_LAB_OR_ONLINE"},
                                {"name": "bushing_tan_delta", "unit": "%", "observability": "REQUIRES_BUSHING_MONITOR"},
                            ],
                            "physical_stress": "Partial discharges, thermal oil cracking (CH4, C2H4), electrical arcing (C2H2), tap-changer contact coking/erosion, bushing moisture ingress.",
                            "degradation_mechanisms": ["Dielectric breakdown / gas generation", "Bushing insulation puncture", "OLTC contact wear"],
                            "health_indicators": ["IEEE C57.104 / Duval DGA gases", "Bushing C1/tan-delta", "Oil acidity & dielectric BDV (kV)"],
                            "eol_criterion_id": "EOL-TRF-OIL-001",
                            "rul_pathway": "Diagnostic screening ONLY; a single DGA reading NEVER yields a valid RUL horizon.",
                            "causal_edges": [],
                        },
                    ],
                },
            ],
        },
        "BESS": {
            "purpose": "Stores and dispatches electrical energy electrochemically across cells/modules/racks managed by BMS and coupled to the grid through a separate bidirectional PCS converter.",
            "subsystems": [
                {
                    "subsystem_id": "BESS-SUB-CELLPACK",
                    "name": "Electrochemical Cells, Modules & Racks",
                    "components": [
                        {
                            "component_id": "BESS-COMP-CELL",
                            "component_name": "Li-Ion Battery Cells (Chemistry-Isolated: NMC / LFP / LCO)",
                            "relevant_for_rul": True,
                            "operating_variables": [
                                {"name": "pack_voltage_v", "unit": "V", "observability": "MEASURED_PUBLIC_NASA_AND_MICROGRID"},
                                {"name": "pack_current_a", "unit": "A", "observability": "MEASURED_PUBLIC_NASA_AND_MICROGRID"},
                                {"name": "soc_pct", "unit": "%", "observability": "DERIVED_BY_2RC_EKF_OR_COULOMB"},
                                {"name": "cell_temp_max_c", "unit": "°C", "observability": "MEASURED_PUBLIC_NASA_AND_MICROGRID"},
                                {"name": "measured_capacity_ah", "unit": "Ah", "observability": "MEASURED_PUBLIC_IN_NASA_CYCLING"},
                            ],
                            "physical_stress": "Calendar high-SOC/high-T SEI growth + cycling intercalation strain, lithium plating (low T / high C-rate), cathode cracking & electrolyte oxidation.",
                            "degradation_mechanisms": ["Loss of Lithium Inventory (LLI)", "Loss of Active Material (LAM)", "Ohmic & charge-transfer impedance growth (Re, Rct)"],
                            "health_indicators": ["SOH_Q = Q(t)/Q_nom (%)", "SOH_R impedance ratio", "Pack weakest-cell min(SOH_j)", "Cell voltage/temp spread"],
                            "eol_criterion_id": "EOL-BESS-CELL-001 / EOL-BESS-PACK-001",
                            "rul_pathway": "Chemistry-isolated capacity-fade & resistance trajectory crossed with engineering SOH_EOL via Particle Filter / probabilistic state-space.",
                            "causal_edges": [
                                {
                                    "edge_id": "BESS-E1",
                                    "relationship": "Current, Voltage & OCV -> SOC State & 2-RC ECM Polarization",
                                    "source_reference": "Wang et al. (2026) Computation 14:47 Eqs. (4)-(7),(14) [p. 3-8]; Ledro et al. (2026) Eqs. (8)-(19) [p. 4-5]",
                                    "asset_and_component": "BESS / BESS_CELL",
                                    "input_variables": ["pack_current_a", "pack_voltage_v", "soc_pct"],
                                    "units": {"I": "A", "V": "V", "R": "Ohm", "C": "F", "Q_n": "Ah"},
                                    "mathematical_relationship": "U = U_OC(z,T) - I*R_0 - U_1 - U_2; SOC(t) = SOC(0) - int(eta*I/(3600*Q_n*SOH_Q)) dt; SOH_k = (C_k/C_N)*(100/|dSOC|)",
                                    "assumptions": ["Chemistry-specific OCV(z) and HPPC parameters (NMC != LFP)", "Discharge segment <= 0.5C & dSOC >= 3% for partial Coulomb SOH"],
                                    "parameter_requirements": ["chemistry", "nominal_capacity_ah", "r0_ohm", "r1_ohm", "c1_f", "r2_ohm", "c2_f"],
                                    "operating_validity_range": "Within cell voltage [V_min, V_max] and T [10 C, 45 C]",
                                    "uncertainty": "EKF voltage RMSE ~1.8-4.2 mV per Ledro Table 3 [p. 5]; LOBO GPR SOH MAE = 0.2956% on NASA cells",
                                    "data_availability_requirements": "Verified in NASA PCoE Zenodo 22964185 (636 cycles, 4 cells)",
                                    "validation_status": "EXPERIMENTALLY_VALIDATED",
                                },
                                {
                                    "edge_id": "BESS-E2",
                                    "relationship": "Cycle/Calendar Stress Trajectory -> First-Passage Capacity EOL & Probabilistic RUL",
                                    "source_reference": "Ledro et al. (2026) Eqs. (20)-(25), Table 5 [p. 5,7]; Terkes et al. (2026) Eqs. (10)-(12) [p. 11]",
                                    "asset_and_component": "BESS / BESS_SYSTEM",
                                    "input_variables": ["soh_pct", "cycle_count"],
                                    "units": {"SOH_Q": "%", "RUL": "cycles or years"},
                                    "mathematical_relationship": "RUL = inf{tau >= 0 : SOH(t+tau) <= SOH_EOL}; PF posteriors t_EOL^(i) = (SOH_EOL - b^(i))/a^(i)",
                                    "assumptions": ["Engineering SOH_EOL separated from commercial warranty", "Linear PF under-covers late nonlinear knee-point fade"],
                                    "parameter_requirements": ["chemistry", "soh_eol_threshold_pct"],
                                    "operating_validity_range": "Requires monotonic negative fade trend over >5 days/cycles",
                                    "uncertainty": "Experimentally measured on NASA PCoE (MAE=28.78 cyc, 90% PI empirical cov=33.3% due to knee acceleration)",
                                    "data_availability_requirements": "Satisfied on B0005, B0006, B0018 (B0007 right-censored at 70.02% SOH)",
                                    "validation_status": "EXPERIMENTALLY_VALIDATED",
                                },
                            ],
                        }
                    ],
                },
                {
                    "subsystem_id": "BESS-SUB-BMS-TMS",
                    "name": "BMS Capability Control & Thermal Management Subsystem",
                    "components": [
                        {
                            "component_id": "BESS-COMP-BMS",
                            "component_name": "Battery Management System (BMS) Capability Envelope",
                            "relevant_for_rul": False,
                            "operating_variables": [
                                {"name": "cell_temp_max_c", "unit": "°C", "observability": "MEASURED"},
                                {"name": "soc_pct", "unit": "%", "observability": "MEASURED_OR_EKF"},
                                {"name": "soh_pct", "unit": "%", "observability": "DERIVED"},
                            ],
                            "physical_stress": "Thermal limits (high/low cell T) and impedance-driven voltage sag trigger BMS dynamic power derating to protect cells.",
                            "degradation_mechanisms": ["Temporary BMS power throttling (distinct from irreversible SOH fade)"],
                            "health_indicators": ["P_max(z, T, SOH_Q)", "Cell voltage & thermal spread"],
                            "eol_criterion_id": "OPERATING_CONSTRAINT_CAPABILITY_NOT_PHYSICAL_EOL",
                            "rul_pathway": "Temporary power constraint P_max(t) computed separately from irreversible ageing.",
                            "causal_edges": [
                                {
                                    "edge_id": "BESS-E3",
                                    "relationship": "Cell Temperature, SOC & SOH -> BMS Available Power Capability",
                                    "source_reference": "Wang et al. (2026) Computation 14:47 Eq. (18) [p. 11], Table 3 [p. 14]",
                                    "asset_and_component": "BESS / BMS_CAPABILITY",
                                    "input_variables": ["cell_temp_max_c", "soc_pct"],
                                    "units": {"P_max": "kW", "k_T": "1/°C", "k_R": "dimless"},
                                    "mathematical_relationship": "P_max(z,T,SOH_Q) = P_rated * [1 - k_T*(T - T_0)_+ - k_R*(1 - SOH_Q)] intersected with [SOC_min, SOC_max]",
                                    "assumptions": ["Does not mix temporary BMS derating with irreversible SOH loss"],
                                    "parameter_requirements": ["rated_power_kw", "derating_k_t_per_c", "derating_k_r"],
                                    "operating_validity_range": "Within verified voltage/temperature bounds",
                                    "uncertainty": "Moderate scenario when cell-specific k_T is unverified",
                                    "data_availability_requirements": "Telemetry + BMS derating configuration",
                                    "validation_status": "VERIFIED_UNIT_ONLY",
                                }
                            ],
                        }
                    ],
                },
                {
                    "subsystem_id": "BESS-SUB-PCS",
                    "name": "Bidirectional Power Conversion System (PCS) Subsystem",
                    "components": [
                        {
                            "component_id": "BESS-COMP-PCS-IGBT",
                            "component_name": "Bidirectional Inverter/Converter IGBTs & DC-Link Capacitors",
                            "relevant_for_rul": True,
                            "operating_variables": [
                                {"name": "pcs_heatsink_temp_c", "unit": "°C", "observability": "UNMEASURED_IN_CELL_DATASETS"},
                                {"name": "pcs_ac_power_kw", "unit": "kW", "observability": "UNMEASURED_IN_CELL_DATASETS"},
                            ],
                            "physical_stress": "Bidirectional switching/conduction losses & DC-bus ripple stress semiconductors and capacitors identically to converter power electronics — NEVER battery electrochemistry.",
                            "degradation_mechanisms": ["IGBT bond-wire/solder fatigue", "PCS capacitor ESR drift"],
                            "health_indicators": ["Converter efficiency, heatsink R_th, IGBT Tj"],
                            "eol_criterion_id": "EOL-BESS-PCS-001",
                            "rul_pathway": "Structurally separated from battery cell/pack ageing (blocked without PCS telemetry).",
                            "causal_edges": [],
                        }
                    ],
                },
            ],
        },
    },
}


def export_knowledge_graph_json(out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(ENGINEERING_RELATIONSHIP_GRAPH, indent=2), encoding="utf-8")
    return out_path


def summarize_knowledge_graph() -> list[dict[str, Any]]:
    rows = []
    for asset_type, adict in ENGINEERING_RELATIONSHIP_GRAPH["assets"].items():
        for sub in adict["subsystems"]:
            for comp in sub["components"]:
                rows.append({
                    "asset_type": asset_type,
                    "subsystem": sub["name"],
                    "component_id": comp["component_id"],
                    "component_name": comp["component_name"],
                    "relevant_for_rul": comp["relevant_for_rul"],
                    "eol_criterion_id": comp["eol_criterion_id"],
                    "edge_count": len(comp["causal_edges"]),
                })
    return rows

