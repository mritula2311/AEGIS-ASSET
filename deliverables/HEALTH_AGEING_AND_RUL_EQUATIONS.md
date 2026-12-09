# HEALTH, AGEING, AND RUL EQUATIONS

**Implementations:** [`engineering/inverter.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/inverter.py), [`engineering/transformer.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/transformer.py), [`engineering/bess.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/bess.py), [`engineering/eol_registry.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/eol_registry.py)

---

## 1. Mathematical Definition of Remaining Useful Life (RUL)

For degradation trajectory vector $\mathbf{x}(t)$ and component-specific end-of-life set $\mathcal{E}_{\text{EOL}}$, conditional RUL is the first hitting time under specified future mission profile $\mathcal{M}_{t:\infty}$:
$$\text{RUL}(t \mid \mathcal{M}) = \inf\big\{\tau \ge 0 : \mathbf{x}(t + \tau \mid \mathbf{x}_{1:t}, \mathcal{M}) \in \mathcal{E}_{\text{EOL}}\big\}$$

**AEGIS Preconditions for Non-Abstained RUL:**
1. Current state $\mathbf{x}(t)$ must come from measured or physics-calibrated inputs (not an uncalibrated guess).
2. $\mathcal{E}_{\text{EOL}}$ must match an approved criterion in `COMPONENT_EOL_REGISTRY`.
3. Future mission profile $\mathcal{M}$ and parameter uncertainty must propagate to an empirical prediction interval (`[p05, p95]`).
4. Missing any prerequisite outputs `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`.

---

## 2. Asset-Specific Governing Equations

### A. PV Inverter Component Ageing & Life
- **Thermal Stress:** $C_i \frac{dT_i}{dt} = P_i(t) - \sum_j \frac{T_i - T_j}{R_{ij}}$
- **Rainflow Cycle Extraction:** ASTM E1049-85 3-point residual stack yielding $(\Delta T_{j,k}, T_{j,\min,k}, w_k, t_{\text{on},k})$.
- **Bayerer Cycle Life & Miner Cumulative Damage:**
  $$N_{f,k} = A (\Delta T_{j,k})^{\beta_1} \exp\!\left(\frac{\beta_2}{T_{j,\min,k} + 273.15}\right) t_{\text{on},k}^{\beta_3} I_B^{\beta_4} V_C^{\beta_5} D^{\beta_6},\qquad D(t) = \sum_k \frac{n_k}{N_{f,k}}$$
  $$\text{RUL}_{\text{IGBT}}(t) = \frac{1 - D(t)}{dD/dt_{\text{annual}}},\qquad U_{\text{sys}} = 1 - (1 - U_{\text{IGBT}})^m$$
- **DC-Link Capacitor Life:** $L_{\text{eff}} = L_0 / \mathbb{E}\left[2^{(T_h - T_{\max})/10} (V_{\text{dc}}/V_{\text{rated}})^{n_v}\right]$.

### B. Power Transformer Cellulose Ageing & Equivalent Life
- **IEC 60076-7 Arrhenius (`110 °C` upgraded):** $V(T_H) = \exp\!\left(\frac{15000}{383.15} - \frac{15000}{T_H + 273.15}\right)$
- **Montsinger Rule (`98 °C` Kraft):** $V(T_H) = 2^{(T_H - 98)/6}$
- **Equivalent Loss of Life:** $LOL(t) = \int_0^t V(T_H(\tau))\,d\tau$
- **Conditional Insulation RUL:**
  $$\text{RUL}_{\text{paper}}(t) = \frac{\max\left(0,\; t_{\text{paperlife}} - LOL(t)\right)}{\bar{V}_{\text{mission}}}$$
  Strictly gated by `estimate_transformer_insulation_rul()` — blocked unless both `initial_lol_hours` and `t_paperlife_hours` plus load factor $K(t)$ exist (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT` on `ETTh2`).

### C. BESS Capacity Fade, Impedance Rise & Particle-Filter RUL
- **Health Indices:** $SOH_Q(t) = \frac{Q(t)}{Q_N} \times 100\%$, $SOH_R(t) = \frac{R_{0,\text{EOL}} - R_0(t)}{R_{0,\text{EOL}} - R_{0,\text{init}}} \times 100\%$.
- **Particle-Filter EOL Crossing *(Ledro et al. 2026 Eqs. 22–25 p. 5)*:** Weighted particles $(a^{(i)}, b^{(i)})$ track fade slope across history $\tau_{1:k}$, projecting:
  $$t_{\text{EOL}}^{(i)} = \frac{SOH_{\text{EOL}} - b^{(i)}}{a^{(i)}},\qquad \text{RUL}_{50} = \text{median}_i(t_{\text{EOL}}^{(i)} - t_k),\qquad \text{PI}_{90} = \left[Q_{0.05}, Q_{0.95}\right]$$
- **Uncertainty Note:** Linear trajectory PF achieves `28.78 cycles MAE` on `NASA PCoE` (`40%/55%/70%` prefixes) while revealing `33.3%` empirical `90%` PI coverage during late knee-point fade — motivating non-linear empirical-exponential knees in future operational deployments.

