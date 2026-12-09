# BESS PHYSICS AND DEGRADATION MODELING

**Module:** [`engineering/bess.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/bess.py), [`asset_modules/bess.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/asset_modules/bess.py)
**Status Labels:** `ESTABLISHED_ENGINEERING_RELATIONSHIP` (Coulomb counting, 2-RC ECM) | `EXPERIMENTALLY_VALIDATED` (NASA PCoE `Zenodo 22964185` LOBO SOH & Particle-Filter RUL) | `NOT_APPLICABLE` for cross-chemistry transfer & uninstrumented PCS.

---

## 1. Subsystem Decomposition & Architectural Separation

1. **Electrochemical Cells (`BESS-COMP-CELL` — Primary Electrochemical Ageing):** Calendar SEI growth ($t, T, SOC$) and cycling LLI/LAM/lithium-plating ($N, DoD, C\text{-rate}, T$) cause capacity fade ($SOH_Q = Q(t)/Q_N$) and internal impedance rise ($R_0, R_{\text{ct}}$, $SOH_R$).
2. **Modules & Packs (`BESS-COMP-PACK`):** Series cell strings are bottlenecked by the weakest series unit (`min_j SOH_cell,j`) plus cell-to-cell voltage spread $\Delta V_{\text{cell}}$ and thermal gradient $\Delta T_{\text{pack}}$.
3. **Battery System (`BESS-COMP-SYSTEM`):** Array-level energy and BMS instantaneous power envelope $P_{\text{charge,allowed}}, P_{\text{discharge,allowed}}$ (temporary dispatch throttling, distinct from permanent capacity fade).
4. **Bidirectional PCS Converter (`BESS-COMP-PCS` — Strictly Isolated Subsystem):** DC/DC and DC/AC IGBT/capacitor fatigue is NEVER inferred from battery cell $SOH_Q$ (`EOL-BESS-PCS-001` returns `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` until converter $T_h/T_j$/current telemetry is supplied).

---

## 2. Deterministic Physical Equations

### 2.1 Partial-Discharge Coulomb Counting `SOH_Q` *(Ledro et al. 2026 Eqs. 8–9 p. 4)*
$$\widehat{SOH}_k = \frac{\sum_{i \in k} I_i \Delta t_i / 3600}{C_N} \cdot \frac{100}{|\Delta SOC_k|} \cdot 100\ [\%]$$
- **Validity Gate:** Executed ONLY over verified quasi-static segments with C-rate $\le 0.5\text{ C}$ and $|\Delta SOC_k| \ge 3\%$.

### 2.2 2-RC Equivalent Circuit Model + EKF SOC *(Wang et al. 2026 Eqs. 4–7, 14 p. 3–8)*
$$U_k = U_{OC}(z_k, T_k) - I_k R_0 - U_{1,k} - U_{2,k}$$
$$U_{m,k+1} = e^{-\Delta t/(R_m C_m)} U_{m,k} + R_m\left(1 - e^{-\Delta t/(R_m C_m)}\right) I_k,\qquad m \in \{1, 2\}$$
- **Chemistry Isolation Guard:** `bess_2rc_ecm_ekf_soc()` verifies `ecm_params["chemistry"] == asset_chemistry` and returns `BLOCKED_CHEMISTRY_MISMATCH` if NMC, LFP, and LCO parameters are mixed.

### 2.3 Internal Resistance & Electrochemical Impedance Indicators
$$R_{\text{eff}} \approx \text{median}\left|\frac{\Delta V}{\Delta I}\right|_{|\Delta I|>5\text{A}},\qquad \text{EIS tracking: } R_e\text{ (electrolyte ohmic)}, \quad R_{ct}\text{ (charge-transfer)}$$

### 2.4 Particle-Filter / Stochastic Capacity Fade Trajectory & RUL *(Ledro et al. 2026 Eqs. 22–25 p. 5)*
$$SOH(t) = a^{(i)} t + b^{(i)},\qquad t_{\text{EOL}}^{(i)} = \frac{SOH_{\text{EOL}} - b^{(i)}}{a^{(i)}},\qquad RUL_{\text{median}} = \text{median}\left(t_{\text{EOL}}^{(i)} - t_{\text{now}}\right)$$
- **Engineering vs. Warranty EOL Policy:** Conventional 70%–80% thresholds depend on customer warranty contract and application (`65%` stationary microgrid in Ledro 2026; `50% SLB / 60% FB` in Terkes 2026; `70%` (`1.40 Ah`) in NASA PCoE cell testing) and are NEVER presented as universal warranty conditions.

---

## 3. Experimental Validation (`NASA PCoE Zenodo 22964185`)
- **Dataset Scope:** 636 full discharge/EIS cycles across 4 LCO 18650 cells (`B0005`: 168 cyc, `B0006`: 168 cyc, `B0007`: 168 cyc right-censored above 70%, `B0018`: 132 cyc; $C_N = 2.0\text{ Ah}$, 24 °C ambient).
- **Anti-Leakage Audit:** Explicitly blocked same-cell random splits and `cycle_index` / `measured_capacity_ah` input leakage highlighted in Khoufi et al. (2026). All models are evaluated strictly via **Leave-One-Battery-Out (LOBO)** on unseen test cells using terminal voltage, temperature, duration, and current descriptors.
- **Known Model Limitation:** Late-life SEI knee-point acceleration causes linear trajectory particle filters to underestimate late-cycle fade slope (`33.3%` empirical 90% PI coverage across early 40%–70% prefixes on NASA cells).

