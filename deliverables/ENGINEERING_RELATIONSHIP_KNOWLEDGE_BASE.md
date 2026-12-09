# Deliverable 1 — Engineering Relationship Knowledge Base (`Gate 1`)

**Version:** `2.0.0` | **Status:** `Implemented` & `Verified` (`engineering/knowledge_graph.py`, `deliverables/engineering_knowledge_graph.json`)

This knowledge base establishes the physical architecture, subsystems, operating variables, stresses, degradation mechanisms, health indicators, EOL boundaries, and RUL pathways across **PV Inverters**, **Power Transformers**, and **Battery Energy Storage Systems (BESS)** *prior* to any AI model selection.

**Core Scientific Invariant:** No relationship is included merely because two signals correlate statistically; every edge encodes an energy balance, heat-transfer equation, fatigue law, or electrochemical state equation, with explicit provenance and abstention rules.

---

## 1. Common Causal Architecture
$$\text{Asset} \longrightarrow \text{Subsystem} \longrightarrow \text{Component} \longrightarrow \text{Operating Variables} \longrightarrow \text{Physical Stress} \longrightarrow \text{Degradation Mechanism} \longrightarrow \text{Health Indicator} \longrightarrow \text{EOL Criterion} \longrightarrow \text{RUL}$$

Critically, the seven engineering tasks below are **never treated as interchangeable**:
1. **Anomaly detection** (statistical departure from nominal envelope; cannot diagnose physical fault alone).
2. **Fault diagnosis** (isolating specific sensor/cooling/electrical modes via physics + verified multi-class labels).
3. **Condition assessment** (instantaneous operating margin, e.g. $P_{\text{available}}$ thermal/current derating).
4. **Degradation estimation** (irreversible state change: $\Delta V_{ce}$, ESR/capacitance drift, cellulose DP/LOL, $SOH_Q$, $SOH_R$).
5. **Ageing assessment** (rate of irreversible state consumption under thermal/electrical history).
6. **Failure probability** (probabilistic $B_x$/Weibull survival over population/series system).
7. **RUL prediction** ($\inf\{\tau \ge 0 : x(t+\tau) \in \mathcal{E}_{\text{EOL}}\}$ conditioned on verified current state, EOL boundary, and future mission scenario).

---

## 2. PV Inverter Physical Architecture & Pathways

### Subsystems & RUL Relevance
| Subsystem | Components | RUL Relevant? | Primary Physical Stress & Degradation Pathway | Data Status in Public SCADA (`Zenodo 17775544`) |
|---|---|---|---|---|
| **Power Semiconductor Stage** | IGBT / SiC / GaN modules (configuration dependent) | **Yes** | Conduction + switching loss $P_{\text{tot}}(t)$ $\to$ thermal impedance $\to$ mean $T_{j,m}$ & cyclic $\Delta T_j$ $\to$ CTE mismatch thermo-mechanical strain $\to$ bond-wire lift-off & solder fatigue $\to$ Miner $D(t)$ | `NOT_MEASURED` (`Tj`, `heatsink_temp_c`, `dc_power_kw`, Bayerer constants absent) |
| **Gate-Drive & Auxiliary** | Gate drivers, optocouplers, bias supply | No (lacks public model) | Gate oxide bias/thermal drift & optocoupler CTR decay | `UNAVAILABLE` |
| **DC Input & DC-Link** | DC-link capacitors (Al-electrolytic vs film) | **Yes** | $I_{\text{ripple}}^2 \cdot ESR(f,T)$ core self-heating + $V_{\text{dc}}$ polarization $\to$ electrolyte evaporation (Al-elec) or film self-healing erosion $\to$ $C/C_0 \downarrow$, $ESR/ESR_0 \uparrow$ | `UNAVAILABLE` (requires $T_{\text{core}}$, $V_{\text{dc}}$, dielectric type) |
| **Thermal Management** | Heatsink, TIM, cooling fans/filters | **Yes (Condition/Fouling)** | Fan bearing wear & fin dust fouling increase $R_{\text{th},h-a}$, accelerating IGBT temperature swing without changing silicon fatigue parameters | `UNAVAILABLE` in `Zenodo 17775544`; synthetic fault in `synthetic_pv_benchmark` |
| **AC Output & Control** | LCL inductors, relays, MPPT/derating firmware | Capability Only | Grid voltage/frequency bounds, apparent power $P^2+Q^2 \le S^2$, firmware thermal foldback $\to$ **temporary capability constraint**, NOT irreversible fatigue | **Measured** (`ac_power_kw`, irradiance, ambient `T_a` in `Zenodo 17775544`) |

### Key PV Boundary Rules
- **Efficiency & Loss Boundary:** $\eta = P_{\text{AC}}/P_{\text{DC}}$ requires consistent simultaneous DC & AC power above minimum load; $P_{\text{DC}} - P_{\text{AC}}$ is **total conversion loss** (magnetics, filter, fans, semiconductors) and MUST NOT be substituted for IGBT loss $P_{\text{IGBT}}$.
- **Temperature Provenance Isolation:** Directly measured $T_j$ (optical/$V_{ce}$ sense), RC physics-estimated $T_j$, ML-predicted $T_j$, and synthetic $T_j$ proxies (`SYNTHETIC_PROXY`) never mix.

---

## 3. Power Transformer Physical Architecture & Pathways

### Subsystems & RUL Relevance
| Subsystem | Components | RUL Relevant? | Primary Physical Stress & Degradation Pathway | Data Status (`ETTh2`) |
|---|---|---|---|---|
| **Core & Windings** | Silicon-steel core, HV/LV copper windings | Indirect (Thermal Driver) | $I^2 R$ + stray losses $K(t)^2$ + core loss $\to$ dynamic oil & winding hotspot $\Theta_H(t) = \Theta_{TO} + \Delta\Theta_H$ | Only `top_oil_temp_c` & 6 unscaled loads (`ETTh2` lacks $T_a$, $K(t)$ rating, heat-run constants) |
| **Solid Cellulose Insulation** | Kraft / thermally upgraded paper | **Yes (Primary Life Limiter)** | Absolute-Kelvin thermal hydrolysis/pyrolysis $V(T_H) = \exp[B(1/T_{\text{ref}} - 1/T_H)]$ + moisture & oxygen acceleration $\to$ DP decline ($1000 \to 200$) $\to$ $LOL(t) \ge t_{\text{paperlife}}$ | `NOT_TESTABLE` (`ETTh2` has zero EOL/DP/moisture/load-rating ground truth) |
| **Dielectric Oil, Bushings & OLTC** | Mineral/ester oil, condenser bushings, tap changer | Screening Only | Arcing ($C_2H_2$), partial discharge ($H_2$), paper thermal decomposition ($CO/CO_2$, furans), bushing $\tan\delta$ rise | `UNAVAILABLE` (oil temperature alone CANNOT infer DGA or insulation RUL) |

### Key Transformer Boundary Rules
- **Standard Isolation:** IEC 60076-7 (2018) and IEEE C57.91 definitions/exponents are never mixed silently; cooling class (`ONAN`, `ONAF`, `KNAN`, `OFAF`) and oil type (mineral vs natural ester) must match configured parameters.
- **Kelvin Mandate:** Every Arrhenius evaluation strictly enforces $T_{\text{K}} = T_{^\circ\text{C}} + 273.15$.

---

## 4. BESS Physical Architecture & Pathways

### Subsystems & RUL Relevance
| Subsystem | Components | RUL Relevant? | Primary Physical Stress & Degradation Pathway | Data Status (`NASA PCoE Zenodo 22964185`) |
|---|---|---|---|---|
| **Cells, Modules & Packs** | Electrodes, separator, electrolyte (NMC vs LFP vs LCO isolated) | **Yes** | Calendar ageing $f_{\text{cal}}(t, T, SOC)$ (SEI growth) + Cycling ageing $f_{\text{cyc}}(N, DoD, C, T)$ (LLI, LAM, Li plating) $\to$ $Q$ capacity fade ($SOH_Q$), resistance growth ($R_e, R_{ct}$ / $SOH_R$), pack bottleneck $\min_j SOH_j$ | **Measured Public (`636` cycles across `B0005, B0006, B0007, B0018`)**: Capacity, `Re`, `Rct`, `V`, `T`, duration, current |
| **BMS & Thermal Control** | BMS limits, HVAC/liquid loop | Capability Only | High/low cell $T$, SOC limits & voltage sag trigger temporary BMS power throttling $P_{\max}(z,T,SOH_Q)$ | Condition-dependent operating boundary; distinct from irreversible capacity loss |
| **Bidirectional PCS** | Converter IGBTs, DC-link capacitors, filters | **Yes (Separate Asset Boundary)** | Power-electronics switching/conduction losses & capacitor ripple $\to$ **structurally separated from electrochemical cell SOH/RUL** | `UNAVAILABLE` in cell-cycling datasets; gated independently via `EOL-BESS-PCS-001` |

---

## 5. Variable Classification Summary
| Provenance Category | Meaning | Permitted Use |
|---|---|---|
| `MEASURED_PUBLIC` | Direct public sensor channel (e.g. `ac_power_kw` in `17775544`, `Capacity_Ah` in `22964185`, `OT` in `ETTh2`) | Primary operational & ML target evidence |
| `DERIVED_FROM_MEASURED` | Deterministic calculation from verified measured channels ($\eta = P_{ac}/P_{dc}$, Rainflow cycles, Coulomb $SOH$) | Engineering indicators when ALL inputs verified |
| `PUBLISHED_REFERENCE` | Peer-reviewed / IEC / datasheet parameter (`IFS150B12N3E-B31` Table 3, `Ramirez 2025` Table 1) | Scenario execution ONLY when explicitly opted in / hardware-matched |
| `SYNTHETIC_PROXY` | Controlled synthetic benchmark (`synthetic_pv_benchmark`) | Software, thermal-pipeline & fault-gate verification ONLY |
| `USER_SUPPLIED` | Verified site/asset nameplate configuration | Asset-specific engineering & capability gating |
| `UNKNOWN` | Absent signal or parameter | Disables dependent model; triggers abstention / VOI ranking |

