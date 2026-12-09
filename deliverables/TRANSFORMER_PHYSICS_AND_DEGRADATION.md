# POWER TRANSFORMER PHYSICS AND DEGRADATION MODELING

**Module:** [`engineering/transformer.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/transformer.py), [`asset_modules/transformer.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/asset_modules/transformer.py)
**Status Labels:** `PUBLISHED_MODEL` (IEC 60076-7:2018 thermal & cellulose ageing) | `NOT_VALIDATED` / `NOT_TESTABLE` for field insulation RUL on public `ETTh2`.

---

## 1. Subsystem Decomposition & RUL Relevance

1. **Solid Cellulose Kraft / Thermally Upgraded Insulation (`TRF-COMP-CELLULOSE` — Primary RUL Limiter):** Irreversible hydrolysis, pyrolysis, and oxidation break cellulose polymer chains (Degree of Polymerization $DP$: $\sim 1000 \to 200$). Unlike oil, paper insulation cannot be reconditioned online.
2. **Mineral / Natural Ester Dielectric Oil (`TRF-COMP-OIL` — Screening & Cooling Medium):** Conveys $I^2 R$ + core heat to radiators and accumulates dissolved fault gases ($H_2, CH_4, C_2H_4, C_2H_6, C_2H_2, CO, CO_2$) and moisture.
3. **Windings & Core (`TRF-COMP-WND` — Thermal Stress Driver):** Load factor $K(t) = I/I_{\text{rated}}$ produces squared copper/stray heating $K(t)^y$, elevating hot-spot temperature $\Theta_H(t)$.
4. **Condenser Bushings & OLTC (`TRF-COMP-BUSH` — Condition Screening):** Monitored via capacitance / $\tan\delta$ leakage current and OLTC contact wear when available (`EOL-TRF-BUSH-001`).

---

## 2. Governing Physical Equations (`PUBLISHED_MODEL`)

### 2.1 IEC 60076-7 (2018) Dynamic Top-Oil & Winding Hot-Spot *(Ramirez et al. 2025 Eqs. 1–4 p. 3)*
$$\Theta_H(t) = \Theta_{TO}(t) + \Delta\Theta_{H1}(t) - \Delta\Theta_{H2}(t)$$
$$k_{22}\tau_w \frac{d\Delta\Theta_{H1}}{dt} = k_{21}\Delta\Theta_{H,R} K(t)^y - \Delta\Theta_{H1},\qquad \frac{\tau_o}{k_{22}}\frac{d\Delta\Theta_{H2}}{dt} = (k_{21}-1)\Delta\Theta_{H,R} K(t)^y - \Delta\Theta_{H2}$$
- **Required Heat-Run Parameters (`engineering/registry.py`):** `delta_theta_or_c`, `delta_theta_hr_c`, `k21`, `k22`, `tau_o_min`, `tau_w_min`, `y_winding_exp`, and explicit `cooling_mode` (`ONAN`, `ONAF`, `KNAN`, `OFAF`).
- **Isolation Invariant:** Ramirez (2025) Table 1 constants for the 1100 kVA Sierra Brava natural-ester unit (`KNAN`, $\Delta\Theta_{H,R}=15.1\text{ K}$, $k_{21}=2.32$, $k_{22}=2.05$, $\tau_o=266.8\text{ min}$, $\tau_w=9.75\text{ min}$, $y=1.3$) are tagged `PUBLISHED_REFERENCE` and NEVER silently assumed as nameplate constants for `ETTh2`.

### 2.2 Cellulose Thermal Ageing *(Mandatory Kelvin Scale — Achour 2026 Eq. 12 p. 14; Ramirez 2025 Eq. 34 p. 5)*
- **Thermally Upgraded Paper (`110 °C` reference):**
  $$V(T_H) = \exp\!\left(\frac{15000}{110 + 273.15} - \frac{15000}{T_H + 273.15}\right)\implies V(110^\circ\text{C}) = 1.0000$$
- **Non-Thermally Upgraded Kraft Paper (`98 °C` Montsinger rule):**
  $$V(T_H) = 2^{(T_H - 98)/6}$$
- **Loss of Life Integration:**
  $$LOL(t) = \int_0^t V(T_H(\tau))\,d\tau\ [\text{equivalent ageing hours}],\qquad RUL_{\text{paper}} = \text{remaining equivalent hours adjusted for forecast } \mathbb{E}[V]$$
  *Critical Unit Verification:* `tests/test_multi_asset_engines.py` enforces $V(110^\circ\text{C}) = 1.0 \pm 10^{-4}$ using absolute Kelvin conversion ($T_K = T_{^\circ\text{C}} + 273.15$).

### 2.3 DGA & Moisture Screening (`IEEE C57.104` / IEC 60599 Gated)
`transformer_dga_and_oil_indicators()` executes ONLY when dissolved gas concentrations (`dga_h2_ppm`, `dga_c2h2_ppm`, `dga_ch4_ppm`, `dga_c2h4_ppm`, `oil_moisture_ppm`) are measured. It refuses to infer DGA faults or moisture acceleration from top-oil temperature alone (`INSUFFICIENT_EVIDENCE`).

---

## 3. Public Dataset Scope & Honest Abstention (`ETTh2`)
- **Dataset:** `transformer_etth2` (`17,420` hourly rows of `top_oil_temp_c` (`OT`) + 6 unscaled power load bands `HUFL, HULL, MUFL, MULL, LUFL, LULL`).
- **Missing Field Variables:** Ambient temperature $T_a$, transformer rated MVA/kVA for exact $K(t)$, heat-run constants, winding fiber-optic temperature, moisture, DGA gases, and physical EOL records.
- **Enforced Behaviour:**
  1. Unconfigured inspection cleanly returns `BLOCKED_MISSING_PARAMETERS` for IEC 60076-7 dynamics, `INSUFFICIENT_EVIDENCE` for DGA, and `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` for cellulose RUL.
  2. Reference curves using Sierra Brava Table 1 are isolated in a `PUBLISHED_REFERENCE` scenario tab and never confused with `ETTh2` nameplate health.
  3. Liu et al. (2026) Eq. (11) fixed horizon count `T - W - i*S` is explicitly rejected as physical asset RUL (`NOT_TESTABLE`).

