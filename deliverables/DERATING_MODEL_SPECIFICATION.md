# Deliverable 4 — Derating Model Specification (`Gate 4`)

**Implementation:** [`engineering/derating.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/derating.py) + [`engineering/capability.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/capability.py)
**Status:** `Implemented`, `Executed`, and `Independently verified` (including apparent-power $P^2 + Q^2 \le S^2$ constraint).

---

## 1. Fundamental Engineering Separation
1. **Available Capability Ceiling ($P_{\text{available}}(t)$)** is an instantaneous operating constraint, NOT physical degradation.
2. **Observed Output Reduction ($D(t) = 1 - P_{\text{actual}}(t)/P_{\text{expected,comparable}}(t)$)** is valid ONLY when irradiance $G$, cell/ambient temperature, and operating context are comparable and $P_{\text{expected}} \ge P_{\min,\text{floor}}$ (`2.0 kW`).
3. **Permanent Degradation vs. Temporary Constraints:** Only persistent deficits passing all 6 CPDU evidence gates (`Q_t >= 0.70`, `P_t >= 0.50`, verified model applicability) trigger permanent degradation alerts. Predicted derating is NEVER labelled confirmed permanent ageing.

## 2. Nine Distinct Limitation & Derating Mechanisms (Section 2.4)
| # | Mechanism Category | Mathematical Basis / Detection Logic | Provenance Requirement |
|---|---|---|---|
| 1 | **Manufacturer-Defined Power Curve** | $P_{\text{rated}} \cdot f(T)$ piecewise curve (`T_start`, `T_limit`) | Verified OEM datasheet; `T_start` never invented |
| 2 | **Temperature-Induced Derating** | Foldback when measured/calibrated $T_j > T_{\text{start}}$ | Verified `tj_derate_start_c`, `tj_max_c`, & $T_j$ |
| 3 | **Current-Limit Induced Derating** | $P \le \sqrt{3} V_{LL} I_{\text{AC,max}}$ | Verified `i_ac_max_a`, `v_ac_nom_v` |
| 4 | **Voltage Operating Restrictions** | DC MPPT / over-voltage / AC grid over/under-voltage | Datasheet limits + terminal voltage telemetry |
| 5 | **Grid-Code / Reactive Power ($Q$ Priority)** | $P_{\text{available}} \le \sqrt{S^2 - Q^2} = S \cdot |PF|$ ($P^2+Q^2 \le S^2$) | Measured `power_factor` / $Q$ + `rated_apparent_kva` |
| 6 | **Cooling-System Fault Derating** | Elevated $R_{\text{th},h-a} = (T_h - T_a)/P_{\text{loss}}$ | Heatsink NTC + fan telemetry + loss boundary |
| 7 | **Ageing-Related Permanent Loss** | Persistent sustained shortfall after removing environmental/curtailment causes | Requires CPDU gate open + multi-day persistence |
| 8 | **Temporary Operating Constraint** | SCADA curtailment setpoint (`curtailment_limit_kw`) or transient irradiance ramp | Measured setpoint / curtailment flag |
| 9 | **Unexplained Deficit** | Returns `FURTHER_INVESTIGATION_REQUIRED` when DC power, $T_h$, and curtailment are absent (`Zenodo 17775544`) | Abstains instead of mislabelling irradiance/grid loss as IGBT thermal derating |

