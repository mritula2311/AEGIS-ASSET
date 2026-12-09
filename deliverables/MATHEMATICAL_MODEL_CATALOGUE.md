# Deliverable 2 — Mathematical Model Catalogue (`Gate 2`)

**Status Legend:** `VERIFIED_UNIT_ONLY` | `EXPERIMENTALLY_VALIDATED` | `NOT_TESTABLE` | `INSUFFICIENT_EVIDENCE`

Every equation below is implemented deterministically in Python (`engineering/models.py`, `engineering/inverter.py`, `engineering/transformer.py`, `engineering/bess.py`, `engineering/capability.py`, `engineering/cpdu.py`). The LLM agent layer never executes arithmetic independently.

---

## 1. PV Inverter Mathematical Models

### 1.1 Electrical Power, Apparent Power & Conversion Efficiency
- **Equations:**
  $$P_{\text{DC}} = \frac{V_{\text{DC}} \cdot I_{\text{DC}}}{1000}\ [\text{kW}],\qquad S_{\text{AC}} = \frac{\sqrt{3} \cdot V_{\text{LL}} \cdot I_{\text{L}}}{1000}\ [\text{kVA}],\qquad P_{\text{AC}} = S_{\text{AC}} \cdot PF,\qquad P_{\text{AC}}^2 + Q_{\text{AC}}^2 \le S_{\text{max}}^2$$
  $$\eta = \frac{100 \cdot P_{\text{AC}}}{P_{\text{DC}}}\ [\%],\qquad P_{\text{loss,total}} = \max(0,\, P_{\text{DC}} - P_{\text{AC}})\ [\text{kW}]$$
- **Source:** Standard polyphase balanced AC power relations + `engineering/models.py`.
- **Assumptions & Limitations:** Symmetric 3-phase RMS phasors; $\eta$ gated at $P_{\text{DC}} > 0.2\text{ kW}$. **Critical Boundary:** $P_{\text{loss,total}}$ includes magnetics, filter inductors, and auxiliaries—it MUST NOT be equated with semiconductor switching/conduction losses.
- **Verification Status:** `VERIFIED_UNIT_ONLY` (public Zenodo `17775544` supplies `ac_power_kw` only).

### 1.2 Semiconductor Conduction & Switching Losses
- **Equations *(Sangwongwanich et al. 2020 Eq. 1 p. 3; Ribeiro et al. 2024 Eq. 1 p. 3)*:**
  $$P_{\text{con}} = V_{ce0} I_{c,\text{avg}} + R_{ce} I_{c,\text{rms}}^2\ [\text{W}],\qquad P_{\text{sw}} = f_{\text{sw}}(E_{\text{on}} + E_{\text{off}})\left(\frac{I_{c,\text{rms}}}{I_{\text{ref}}}\right)\left(\frac{V_{\text{dc}}}{V_{\text{ref}}}\right)\ [\text{W}]$$
- **Parameters Required:** `vce0_v`, `rce_ohm`, `e_on_j`, `e_off_j`, `f_sw_hz`, `i_ref_a`, `v_ref_v`.
- **Verification Status:** `VERIFIED_UNIT_ONLY` (blocked when datasheet constants absent).

### 1.3 Thermal Network: Foster vs. Cauer Justification
- **Governing Equations *(Sangwongwanich 2020 Eq. 2; Alavi 2024 p. 5; Ribeiro 2024 Eq. 2)*:**
  - Steady-state approximation: $T_j = T_c + P_{\text{loss}} R_{\text{th}(j\text{-}c)}$ (`allow_uncalibrated_demo=False` blocks uncalibrated use).
  - N-node transient RC ODE: $C_i \frac{dT_i}{dt} = P_i(t) - \sum_j \frac{T_i - T_j}{R_{ij}}$, integrated via unconditionally stable Backward Euler `(diag(C/dt) + K) T_{k} = (C/dt) T_{k-1} + b` in `solve_thermal_rc_network()`.
- **Foster vs. Cauer Selection Rule:** **Cauer** grounded ladders preserve physical node temperatures (chip $\to$ solder $\to$ baseplate $\to$ TIM $\to$ heatsink) allowing direct coupling when heatsink NTC $T_h$ is measured; **Foster** curves are compact curve fits of vendor $Z_{\text{th}}(t)$ where internal nodes have no physical location.
- **Verification Status:** `VERIFIED_UNIT_ONLY` (`synthetic_pv_benchmark` evaluates software behavior; public `17775544` lacks $T_h$ and $T_j$).

### 1.4 ASTM E1049-85 Rainflow & Bayerer Fatigue + Miner Rule
- **Equations *(Ribeiro et al. 2024 Eqs. 11–14 Table 3 p. 5–6; Sangwongwanich 2020 Eqs. 3–4)*:**
  $$N_f = A (\Delta T_j)^{\beta_1} \exp\!\left(\frac{\beta_2}{T_{j,\min} + 273.15}\right) t_{\text{on}}^{\beta_3} I_B^{\beta_4} V_C^{\beta_5} D^{\beta_6},\qquad D(t) = \sum_k \frac{n_k}{N_{f,k}},\qquad U_{\text{sys}} = 1 - (1 - U_{\text{IGBT}})^m$$
- **Assumptions & Limitations:** Experimental validity region per Ribeiro Table 3: $45\text{ K} \le \Delta T_j \le 150\text{ K}$, $20^\circ\text{C} \le T_{jm} \le 120^\circ\text{C}$, $1\text{ s} \le t_{\text{on}} \le 15\text{ s}$. Never reuse Si IGBT parameters for SiC/GaN devices.
- **Verification Status:** `VERIFIED_UNIT_ONLY`.

### 1.5 DC-Link Capacitor Life
- **Equation:** $L_{\text{eff}} = L_0 / \mathbb{E}\left[2^{(T_h - T_{\max})/10} (V_{\text{dc}} / V_{\text{rated}})^{n_v}\right]$ (`n_v=3` Al-electrolytic vs `7` film).
- **Verification Status:** `VERIFIED_UNIT_ONLY` / `INSUFFICIENT_EVIDENCE` on SCADA.

---

## 2. Power Transformer Mathematical Models

### 2.1 IEC 60076-7 (2018) Dynamic Top-Oil & Winding Hot-Spot
- **Equations *(Ramirez et al. 2025 Eqs. 1–4 Table 1 p. 3,7)*:**
  $$\Theta_H(t) = \Theta_{TO}(t) + \Delta\Theta_{H1}(t) - \Delta\Theta_{H2}(t)$$
  $$k_{22}\tau_w \frac{d\Delta\Theta_{H1}}{dt} = k_{21}\Delta\Theta_{H,R} K(t)^y - \Delta\Theta_{H1},\qquad \frac{\tau_o}{k_{22}}\frac{d\Delta\Theta_{H2}}{dt} = (k_{21}-1)\Delta\Theta_{H,R} K(t)^y - \Delta\Theta_{H2}$$
- **IEC vs IEEE Rule:** Parameter exponents ($x, y$) and constants ($k_{11}, k_{21}, k_{22}$) belong strictly to IEC 60076-7:2018 and cooling mode (`ONAN`, `ONAF`, `KNAN`, `OFAF`); never mixed with IEEE C57.91 without unit conversion.
- **Verification Status:** `VERIFIED_UNIT_ONLY` against published Ramirez (2025) Table 1 (`max_hotspot_c = 49.65 °C`).

### 2.2 Cellulose Paper Thermal Ageing (Kelvin Mandatory)
- **Equations *(Achour et al. 2026 Eq. 12 p. 14; Ramirez et al. 2025 Eq. 34 p. 5)*:**
  - Thermally upgraded (`110 °C`): $V(T_H) = \exp\!\left(\frac{15000}{383.15} - \frac{15000}{T_H + 273.15}\right)$
  - Non-thermally upgraded (`98 °C`): $V(T_H) = 2^{(T_H - 98)/6}$
  - $LOL(t) = \int_0^t V(T_H(\tau))\,d\tau$
- **Limitation:** Ignores dissolved moisture and oxygen catalysis unless explicitly calibrated; oil temperature alone CANNOT support cellulose RUL (`NOT_TESTABLE` on `ETTh2`).
- **Verification Status:** `VERIFIED_UNIT_ONLY` (rate $V(110^\circ\text{C}) = 1.0000$ verified); RUL on `ETTh2` = `NOT_TESTABLE`.

---

## 3. BESS Mathematical Models

### 3.1 Coulomb-Counting SOC & Partial-Discharge SOH
- **Equations *(Ledro et al. 2026 Eqs. 8–9 p. 4)*:**
  $$SOC(t) = SOC(0) - \frac{100}{3600\, C_n}\int_0^t \eta(I) I(\tau)\,d\tau,\qquad \widehat{SOH}_k = \frac{\sum I_i \Delta t_i / 3600}{C_N}\cdot\frac{100}{|\Delta SOC_k|}\cdot 100\ [\%]$$
- **Validity Gate:** Discharge C-rate $\le 0.5\text{ C}$, $|\Delta SOC_k| \ge 3\%$.

### 3.2 2-RC Equivalent Circuit Model + EKF
- **Equations *(Wang et al. 2026 Eqs. 4–7, 14 p. 3–8)*:**
  $$U_k = U_{\text{OC}}(z_k, T_k) - I_k R_0 - U_{1,k} - U_{2,k},\qquad U_{m,k+1} = e^{-\Delta t/(R_m C_m)} U_{m,k} + R_m(1 - e^{-\Delta t/(R_m C_m)})I_k$$
- **Chemistry Isolation:** Blocks execution (`BLOCKED_CHEMISTRY_MISMATCH`) if parameter chemistry differs from asset chemistry.

### 3.3 Internal Resistance Growth & Particle-Filter Capacity Fade RUL
- **Equations *(Ledro et al. 2026 Eqs. 22–25; Wang et al. 2026 Eq. 13)*:**
  $$SOH_{Q} = \frac{Q(t)}{Q_N},\qquad R_{\text{eff}} \approx \text{median}\left|\frac{\Delta V}{\Delta I}\right|_{|\Delta I|>5\text{A}},\qquad t_{\text{EOL}}^{(i)} = \frac{SOH_{\text{EOL}} - b^{(i)}}{a^{(i)}}$$
- **Verification Status:** `EXPERIMENTALLY_VALIDATED` on public NASA PCoE cells (`Zenodo 22964185`, 636 cycles across `B0005, B0006, B0007, B0018`): LOBO `GP SOH MAE = 0.2956%`, PF RUL `MAE = 28.78 cycles` (`90%` PI empirical coverage = `33.3%`).

