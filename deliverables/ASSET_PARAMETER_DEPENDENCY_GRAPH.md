# ASSET PARAMETER DEPENDENCY GRAPH SPECIFICATION

**Machine-Readable Implementation:** [`engineering/knowledge_graph.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/knowledge_graph.py) (`v2.0.0`) & [`deliverables/engineering_knowledge_graph.json`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/engineering_knowledge_graph.json)
**Causal Rule:** Every directed edge represents an explicit energy balance, heat-transfer ODE, chemical rate law, or electro-thermal state equation—never a mere empirical correlation.

---

## 1. PV Inverter Causal Edges (`PV-E1` through `PV-CAP-E1`)

```mermaid
flowchart LR
  PV_OP["V_dc, I_dc, I_ac, f_sw"] -->|"Eq. P_con + P_sw"| PV_LOSS["IGBT Loss P_tot (W)"]
  PV_LOSS -->|"Cauer RC: C dT/dt = P - dT/R"| PV_TJ["Junction Temp T_j(t)"]
  TA["Ambient T_a, Airflow"] -->|"Heatsink R_th(h-a)"| PV_TJ
  PV_TJ -->|"ASTM E1049-85 Rainflow"| PV_CYC["Cycles (dT_j, T_jm, t_on)"]
  PV_CYC -->|"Bayerer N_f + Miner sum(n/N_f)"| PV_DMG["Miner Damage D(t) & B10 RUL"]
  V_DC["V_dc, I_ripple, T_h"] -->|"Arrhenius + Voltage Exponent"| CAP_AGE["Capacitor C/C0 & ESR Life"]
  G_POA["POA G(t), T_a(t)"] -->|"NOCT Array Physics"| P_EXP["Expected AC P_exp(t)"]
  P_EXP -->|"CPDU 6-Gate + P^2+Q^2<=S^2"| P_AVAIL["Available Capability P_avail & Derating"]
```

| Edge ID | Inputs & Units | Physical Relationship | Required Parameters | Evidence Gate / Public Status |
|---|---|---|---|---|
| `PV-E1` | `dc_voltage_v` (V), `ac_current_a` (A), `f_sw_hz` (Hz) | Conduction + switching loss $P_{\text{con}}+P_{\text{sw}}$ | `vce0_v, rce_ohm, e_on_j, e_off_j, i_ref_a, v_ref_v` | `BLOCKED_MISSING_PARAMETERS` in `Zenodo 17775544` |
| `PV-E2` | `P_tot` (W), `heatsink_temp_c` (°C) | Backward-Euler N-node Cauer thermal RC ODE | Validated $R_{\text{th}}, C_{\text{th}}$ vector | Verified in `synthetic_pv_benchmark`; blocked in `17775544` |
| `PV-E3` | $T_j(t)$ (°C) | ASTM E1049-85 Rainflow $\to$ Bayerer $N_f$ $\to$ Miner $D(t)$ | `A, beta1..beta6`, `series_switch_count` | Blocks without Bayerer table & calibrated $T_j$ |
| `PV-CAP-E1` | `dc_voltage_v` (V), `hotspot_temp_c` (°C) | Capacitor Arrhenius-voltage $L_{\text{eff}}$ | `L0, T_max, V_rated, n_v` (Al-elec vs film) | Returns `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` if unconfigured |
| `PV-PERF-E1` | `irradiance_wm2` (W/m²), `ambient_temp_c` (°C), `ac_power_kw` (kW) | Expected AC power & constrained $P_{\text{available}}$ (`P^2+Q^2<=S^2`) | `rated_power_kw`, `rated_apparent_kva` | **ACTIVE & VERIFIED** on `Zenodo 17775544` |

---

## 2. Power Transformer Causal Edges (`TRF-E1` through `TRF-E4`)

```mermaid
flowchart LR
  LOAD["Load K(t) = I/I_rated"] -->|"IEC 60076-7 K(t)^y Thermal ODE"| HS["Winding Hot-Spot Theta_H(t)"]
  TA2["Ambient T_a + Top-Oil Theta_TO"] -->|"Thermal Boundary"| HS
  HS -->|"Arrhenius Kelvin V(T_H)"| LOL["Cumulative LOL(t) [eq. hours]"]
  MOIST["Oil Moisture, O2, DP, Initial LOL"] -->|"Paper Depolymerization Boundary"| TRF_RUL["Cellulose RUL (t_paperlife)"]
  DGA["H2, C2H2, CH4, C2H4, CO (ppm)"] -->|"IEEE C57.104 Key Gas Screening"| OIL_HI["Dielectric Health Status"]
```

- **Strict Edge Gate (`TRF-E3`):** `LOL(t)` $\to$ `Cellulose RUL` edge CANNOT be traversed from `top_oil_temp_c` alone; missing $K(t)$ heat-run constants or `initial_lol_hours` forces `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`.
- **DGA Isolation (`TRF-E4`):** Zero directed path connects `top_oil_temp_c` to `DGA fault class`; gas chemistry requires lab/online DGA concentration inputs.

---

## 3. BESS Causal Edges (`BESS-E1` through `BESS-PCS-E1`)

```mermaid
flowchart LR
  IV["I_pack(A), V_pack(V), dSOC"] -->|"2-RC ECM + EKF / Coulomb Counting"| SOC_SOH["SOC(t) & SOH_Q(t)"]
  EIS["Delta V / Delta I, Re, Rct"] -->|"Impedance Growth Tracking"| SOH_R["SOH_R Health Indicator"]
  SOC_SOH -->|"Chemistry-Specific PF Projection"| CELL_RUL["Cell EOL & RUL (at SOH_EOL)"]
  PACK_CELLS["Weakest Cell min_j SOH_j"] -->|"Series String Bottleneck"| PACK_RUL["Pack RUL & Imbalance Status"]
  TEMP_SOC["T_cell_max, SOC, SOH_Q"] -->|"Wang 2026 Eq. 18"| BMS_CAP["Separate P_chg_allowed & P_dis_allowed"]
  PCS_TH["PCS IGBTs, Capacitors (Isolated)"] -.->|"Separate Boundary (Never Cell SOH)"| PCS_RUL["PCS Converter RUL"]
```

