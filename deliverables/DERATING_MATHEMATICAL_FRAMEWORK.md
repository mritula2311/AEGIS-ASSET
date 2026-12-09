# DERATING MATHEMATICAL FRAMEWORK

**Implementation:** [`engineering/capability.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/capability.py) + [`engineering/derating.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/derating.py)
**Status:** `EXPERIMENTALLY_VALIDATED` (PV AC power & P-Q bounds) | `ESTABLISHED_ENGINEERING_RELATIONSHIP` (Transformer & BESS capability constraints).

---

## 1. Constrained Capability Formulation (Strictly Separate from Ageing)

$$\mathbf{P_{\text{available}}(t) = \max P \quad\text{subject to verified thermal, electrical, reactive-power, SOC, and grid-curtailment constraints}}$$
$$P_{\text{derated}}(t) = \max\left(0,\; P_{\text{rated}} - P_{\text{available}}(t)\right),\qquad D(t) = 1 - \frac{P_{\text{actual}}(t)}{P_{\text{expected,comparable}}(t)}$$

*Critical Boundary:* Temporary operating capability curtailment ($P_{\text{available}}(t) < P_{\text{rated}}$ during high ambient temperature, reactive power support, or BMS high-SOC taper) is **NEVER** conflated with permanent irreversible component ageing (IGBT solder fatigue, cellulose DP loss, or BESS capacity fade).

---

## 2. Asset-Class Constrained Envelopes

### A. PV Inverter (`compute_pv_inverter_available_capability`)
Enforces the intersection of verified operating bounds:
1. **Thermal Foldback:** Requires BOTH verified `tj_derate_start_c` and `tj_max_c` plus measured/calibrated `junction_temp_c` (AEGIS never assumes a generic `tj_max - 15` start temperature; absence leaves thermal capability qualified/unverified):
   $$P_{\text{thermal}}(T_j) = \begin{cases} P_{\text{rated}}, & T_j \le T_{\text{start}} \\ P_{\text{rated}} \cdot \text{clip}\!\left(\frac{T_{\max}-T_j}{T_{\max}-T_{\text{start}}},\, 0.05,\, 1.0\right), & T_{\text{start}} < T_j < T_{\max} \\ 0.05\,P_{\text{rated}}, & T_j \ge T_{\max} \end{cases}$$
2. **Apparent Power & Reactive Priority (`P^2 + Q^2 <= S^2`):**
   $$P_{\text{PQ}}(t) = \sqrt{\max(0, S_{\text{rated}}^2 - Q(t)^2)} \quad\text{or}\quad S_{\text{rated}}\cdot |PF(t)|\implies \text{binding: }\texttt{REACTIVE\_POWER\_PQ\_CEILING}$$
3. **AC Current Ceiling:** $P_{I}(t) = \sqrt{3}\, V_{LL}\, I_{\text{AC,max}} / 1000$.
4. **External Grid Curtailment:** $P_{\text{curt}}(t)$ when metered curtailment setpoint exists.

All 9 derating classifications (`Manufacturer curve`, `IGBT thermal`, `AC/DC current ceiling`, `Voltage limit`, `Q-priority P-Q limit`, `Cooling fouling`, `Permanent ageing`, `Temporary grid curtailment`, `Unexplained deficit -> FURTHER_INVESTIGATION_REQUIRED`) are preserved explicitly in [`DERATING_MODEL_SPECIFICATION.md`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/DERATING_MODEL_SPECIFICATION.md).

### B. Power Transformer (`compute_transformer_loading_capability`)
$$S_{\text{available}}(t) = \min\Big(S_{\text{rated}},\; S_{\text{hotspot}}(\Theta_H(t)),\; S_{\text{top-oil}}(\Theta_{TO}(t))\Big)$$
Outputs explicit `thermal_loading_capability_kva`, `latest_derated_capability_kva`, `emergency_loading_allowance`, and `missing_verified_limits` (`top_oil_max_c`, `hotspot_max_c`), cleanly isolating transient thermal loading capability from cumulative IEC 60076-7 insulation loss-of-life.

### C. BESS Bidirectional Charge vs. Discharge Envelope (`compute_bess_bms_power_capability` — Wang 2026 Eq. 18 p. 11)
$$P_{\text{charge,allowed}}(t) = \min\Big(P_{\text{chg,thermal}}(T, SOH_Q),\; P_{\text{chg,current}},\; P_{\text{chg,SOC}},\; P_{\text{PCS,rated}}\Big)$$
$$P_{\text{discharge,allowed}}(t) = \min\Big(P_{\text{dis,thermal}}(T, SOH_Q),\; P_{\text{dis,current}},\; P_{\text{dis,SOC}},\; P_{\text{PCS,rated}}\Big)$$
- Applies Wang et al. (2026) thermal & impedance factor $f(T, SOH_Q) = \text{clip}(1 - k_T(T_{\max}-T_0)_+ - k_R(1-SOH_Q), 0, 1)$, enforces separate upper-SOC charge throttling (`BMS_SOC_UPPER_CHARGE_BOUND`) vs lower-SOC discharge throttling (`BMS_SOC_LOWER_DISCHARGE_BOUND`), and keeps `charge_binding_constraint` / `discharge_binding_constraint` strictly separate!

