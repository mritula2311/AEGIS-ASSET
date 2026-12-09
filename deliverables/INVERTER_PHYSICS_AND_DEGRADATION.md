# PV INVERTER PHYSICS AND DEGRADATION MODELING

**Module:** [`engineering/inverter.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/inverter.py), [`engineering/models.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/models.py), [`asset_modules/pv_inverter.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/asset_modules/pv_inverter.py)
**Status Labels:** `ESTABLISHED_ENGINEERING_RELATIONSHIP` (electrical & thermal ODEs) | `PUBLISHED_MODEL` (Ribeiro 2024 / Sangwongwanich 2020 Bayerer-Miner) | `NOT_APPLICABLE` / `INSUFFICIENT_DATA` on public `Zenodo 17775544` for semiconductor $T_j$/RUL.

---

## 1. Subsystem Decomposition & RUL Relevance

1. **Power Semiconductor Stage (`PV-COMP-IGBT` — RUL Relevant):** Switching/conduction losses generate thermal stress across die-attach solder and aluminum bond wires.
2. **DC-Link Capacitor Bank (`PV-COMP-CAP` — RUL Relevant):** Ripple current $I_{\text{ripple}}$ and DC voltage stress drive electrolyte dry-out ($C/C_0 \downarrow$, $ESR/ESR_0 \uparrow$) or metallized film self-healing erosion.
3. **Thermal Management / Cooling (`PV-COMP-COOL` — Condition & Fouling Relevant):** Fan speed decay or dust obstruction increases effective heatsink-to-ambient thermal resistance $R_{\text{th},h-a}$, amplifying $T_j$ swings.
4. **Gate-Drive, Control & LCL Filter Stage:** Topology/grid-code operational envelope (`P^2 + Q^2 <= S^2`); excluded from component RUL when public telemetry lacks gate-oxide or harmonic current instrumentation.

*Architecture Guard:* Si IGBT curves are never applied blindly to SiC MOSFET or GaN topologies (Kshatri et al. 2026 cross-audit).

---

## 2. Deterministic Physical Equations

### 2.1 Electrical Power & Conversion Efficiency (`ESTABLISHED_ENGINEERING_RELATIONSHIP`)
$$P_{\text{dc}} = \frac{V_{\text{dc}} I_{\text{dc}}}{1000}\ [\text{kW}],\qquad S_{\text{ac}} = \frac{\sqrt{3} V_{LL} I_L}{1000}\ [\text{kVA}],\qquad P_{\text{ac}} = S_{\text{ac}} PF$$
$$\eta_{\text{inv}}(t) = \frac{100 \cdot P_{\text{ac}}(t)}{P_{\text{dc}}(t)}\ [\%]\quad\text{(evaluated strictly when simultaneous } P_{\text{dc}} > P_{\min}\text{ exists)}$$

### 2.2 Semiconductor Losses (`PUBLISHED_MODEL` — Sangwongwanich 2020 Eq. 1 p. 3; Ribeiro 2024 Eq. 1 p. 3)
$$P_{\text{con}} = V_{ce0} I_{c,\text{avg}} + R_{ce} I_{c,\text{rms}}^2\ [\text{W}],\qquad P_{\text{sw}} = f_{\text{sw}} (E_{\text{on}} + E_{\text{off}}) \left(\frac{I_{c,\text{rms}}}{I_{\text{ref}}}\right)\left(\frac{V_{\text{dc}}}{V_{\text{ref}}}\right)\ [\text{W}]$$
**Boundary Guard:** Total inverter losses $P_{\text{dc}} - P_{\text{ac}}$ include LCL magnetics, fan loads, and wiring losses; AEGIS blocks substituting $P_{\text{dc}} - P_{\text{ac}}$ directly as semiconductor loss $P_{\text{IGBT}}$.

### 2.3 Thermal RC Network & Foster vs. Cauer Choice (`ESTABLISHED_ENGINEERING_RELATIONSHIP`)
$$C_i \frac{dT_i}{dt} = P_i(t) - \sum_{j} \frac{T_i - T_j}{R_{ij}},\qquad T_j(t)_{\text{steady}} = T_c(t) + P_{\text{loss}}(t) R_{\text{th}(j-c)}$$
- **Foster Network ($Z_{\text{th}}(t) = \sum R_i(1 - e^{-t/R_i C_i})$):** Compact mathematical curve fit of datasheet transient impedance; intermediate nodes lack direct physical spatial coordinates.
- **Cauer Ladder (`solve_thermal_rc_network` Backward Euler):** Grounded physical thermal capacitances representing silicon die $\to$ solder $\to$ baseplate $\to$ TIM $\to$ heatsink; mandatory when measured heatsink NTC $T_h$ couples as an external boundary node.
- **Sampling Stability:** When $\Delta t_{\text{SCADA}} > 0.2 \min_i(R_i C_i)$, AEGIS sub-steps integration internally and warns that 5-minute SCADA misses sub-second line-frequency switching ripple $\Delta T_j$ without two-pulse/low-frequency correction (Sangwongwanich 2020 p. 7; Ribeiro 2024 p. 4).

### 2.4 Rainflow Counting, Bayerer Fatigue & Miner Rule (`PUBLISHED_MODEL`)
- **ASTM E1049-85 Rainflow:** `extract_thermal_cycles_rainflow()` extracts cycle amplitude $\Delta T_{j,k}$, minimum temperature $T_{j,\min,k}$, half-cycle weight (`0.5` or `1.0`), and heating dwell $t_{\text{on}}$.
- **Bayerer Life Equation (Ribeiro 2024 Eq. 11 p. 5; Sangwongwanich 2020 Eq. 3 p. 5):**
  $$N_{f,k} = A\, (\Delta T_{j,k})^{\beta_1} \exp\!\left(\frac{\beta_2}{T_{j,\min,k} + 273.15}\right) t_{\text{on},k}^{\beta_3} I_B^{\beta_4} V_C^{\beta_5} D_{\text{wire}}^{\beta_6}$$
- **Miner Damage & Series Reliability (Ribeiro 2024 Eqs. 13–14 p. 6):**
  $$D(t) = \sum_k \frac{n_k}{N_{f,k}},\qquad U_{\text{sys}}(t) = 1 - \left(1 - U_{\text{IGBT}}(t)\right)^m\quad (m = \text{series switches})$$
  *Limitation:* Linear Miner summation neglects load-sequence interaction and sub-elastic fatigue endurance; $D=1.0$ denotes parameterized statistical end-of-life ($B_{10}/B_{50}$), NOT deterministic fracture.

### 2.5 DC-Link Capacitor Ageing (`CANDIDATE_MODEL` / Datasheet Gated)
$$L_{\text{eff}} = \frac{L_0}{\mathbb{E}\left[2^{(T_h - T_{\max})/10} (V_{\text{dc}}/V_{\text{rated}})^{n_v}\right]}$$
with dielectric-dependent voltage exponent (`n_v=3` aluminum electrolytic vs `n_v=7` metallized polypropylene film), strictly returning `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` if capacitor technology or core temperature are absent.

---

## 3. Public Data Eligibility (`Zenodo 17775544` vs `synthetic_pv_benchmark`)
- On `Zenodo 17775544` (`MEASURED_PUBLIC`): **PV Array Power Baseline**, **Performance Ratio / Contextual Residual**, and **Unsupervised Operating Regimes** are `ELIGIBLE` & `EXPERIMENTALLY_VALIDATED`.
- On `Zenodo 17775544`, electrical DC efficiency, heatsink $R_{\text{th},h-a}$, RC thermal $T_j$, Bayerer fatigue, and capacitor RUL correctly trigger `NOT_APPLICABLE` / `INSUFFICIENT_DATA`.
- `synthetic_pv_benchmark` (`SYNTHETIC_PROXY`) exercises the thermal RC, Rainflow, fault-classification, and Miner pipelines solely as **software and benchmark verification**, never field validation.

