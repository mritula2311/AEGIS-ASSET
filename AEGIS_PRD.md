# AEGIS Asset Intelligence — Master Product Requirements & Engineering Specification (`AEGIS_PRD.md`)

**Document Status:** Authoritative Consolidation (`v4.1`)  
**Central Purpose:** *AI-Driven Asset Health, Ageing, Derating & Remaining Useful Life Assessment for PV Inverters, Power Transformers, and Battery Energy Storage Systems (BESS).*  
**Operating Boundary:** Decision-support engineering software only. Automated PLC/SCADA write-back, setpoint actuation, and autonomous maintenance execution are strictly prohibited.

---

## 1. Product Vision & Scope

AEGIS Asset Intelligence transforms heterogeneous SCADA, meteorological, cycling, and maintenance telemetry into **traceable, uncertainty-calibrated, physics-grounded engineering assessments**.

### Target Asset Modules & Strict Isolation Rules

| Asset Category | Module Implementation | Current Validation Status | Strict Domain Isolation Rules |
|---|---|---|---|
| **PV Inverters** | `asset_modules/pv_inverter.py`, `engineering/inverter.py`, `engineering/derating.py` | `ACTIVE_WITH_LIMITATIONS` (`Zenodo 17775544` public AC + weather; `synthetic_pv_benchmark` thermal proxy) | Power/thermal RC/Bayerer fatigue equations apply exclusively to PV inverter power stages. Missing $P_{DC}$ or $T_h$/$T_j$ signals block dependent equations cleanly. |
| **Power Transformers** | `asset_modules/transformer.py`, `engineering/transformer.py` | `DEVELOPMENT_UNCONFIGURED` (`ETTh2` top-oil temp + 6 electrical loads) | Uses IEC 60076-7:2018 thermal top-oil/hot-spot ODEs and cellulose ageing. Oil temperature alone **never** unlocks winding/insulation RUL (`NOT_TESTABLE` without DGA, moisture, and failure/heat-run labels). |
| **Battery Energy Storage (BESS)** | `asset_modules/bess.py`, `engineering/bess.py` | `VALIDATED_PUBLIC_CELLS` (`NASA PCoE Zenodo 22964185`, 4 LCO 18650 cells) | Keeps Coulomb counting (`SOH_Q`), 2-RC ECM + EKF (`SOC`), and Particle Filter RUL isolated from PCS converter equations and strictly isolated per chemistry (`NASA_LCO_18650`, `NMC`, `LFP`). |

---

## 2. Non-Negotiable Engineering & Provenance Principles

### 2.1 Seven Isolated Problem Classes
AEGIS strictly separates these engineering quantities across backend engines, UI components, and reports:
1. **Anomaly Detection** (`RAW_ANOMALY` / `PERSISTENT_ANOMALY`) — statistical or sensor deviations from expected behavior.
2. **Fault Diagnosis** — localized fault mechanisms (stuck sensor, cooling fouling, switching fault) requiring corroborating signatures.
3. **Instantaneous Capability / Derating** (`P_available(t)`, `derating_pct`) — recoverable operational power ceiling curtailment constrained by temperature, irradiance, or $S_{rated}$; distinct from permanent wear-out.
4. **Irreversible Degradation Estimation** — accumulated physical damage ($D_{\text{Miner}}$, $SOH_Q$ loss, paper DP reduction).
5. **Ageing Rate Quantification** — cumulative rate of degradation accumulation over operating stress profiles.
6. **Reliability / Failure Probability** — Weibull/population survival ($B_{10}$, series switch bottleneck scaling).
7. **EOL-Conditioned Remaining Useful Life (RUL)** — first-passage time until verified End-of-Life criterion is crossed.

### 2.2 Strict 7-Tier Visual & Backend Provenance Taxonomy
Every KPI, table cell, chart series, parameter, and report entry MUST expose its provenance:

| Label | Meaning | Visual Contract |
|---|---|---|
| `MEASURED` | Directly recorded field or benchmark sensor telemetry (`zenodo_17775544`, `ETTh2`, `NASA PCoE`) | Solid cobalt-blue series (`#0047AB`) & `MEASURED` badge |
| `DERIVED` | Deterministically calculated from verified measured inputs (`expected_pv_power_baseline`, `derating_pct`, $S=\sqrt{P^2+Q^2}$) | Teal/slate series & `DERIVED` badge |
| `PREDICTED` | Produced by a SHA-256-verified, non-deprecated ML/DL model (`>= NOW` forecast or holdout prediction with calibrated intervals) | Dashed amber/indigo line (`>= NOW`) + CI/PI shaded band + model version/MAE/horizon metadata |
| `SIMULATED` | Produced from isolated `synthetic_pv_benchmark` or synthetic RC ODE runs | Dotted/violet style & `SIMULATED` badge (never mixed with `MEASURED` metrics) |
| `PUBLISHED_REFERENCE` | Sourced from peer-reviewed literature or published standards (`Bayerer CIPS 2008`, `Ribeiro 2024`, `IEC 60076-7`) | `PUBLISHED_REFERENCE` badge + exact citation/page |
| `UNAVAILABLE` | Required measured signal or asset parameter absent in active dataset (`dc_power_kw`, `junction_temp_c`, `rth_jc`) | Explicit empty/withheld indicator — never silently replaced with zero or invented defaults |
| `INSUFFICIENT_EVIDENCE` | Sample size, calibration curve, or CPDU persistence insufficient to support conclusion (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`) | Explicit abstention status + Value-of-Information (`VoI`) recommendation |

---

## 3. Master Physics, Equations & Literature Evidence Matrix

### 3.1 Audited Literature Foundations (`15` Sources)
- **Sangwongwanich, Wang & Blaabjerg (2020), *IEEE OJPEL* 1:407–419** (`Reduced-Order Thermal Modeling`, pp. 3–8): IGBT loss decomposition, Lumped Foster RC (`tau_jc ~ 1s`, `tau_ca ~ 10min`), Bayerer fatigue (`A=9.34e14`, `VC=12`, `t_on > 1s`), Miner linear damage.
- **Ribeiro et al. (2024), *Eletrônica de Potência* 29:e202438** (pp. 1–10): 40 kW inverter `IFS150B12N3E-B31` (`R_th_jc=0.2 K/W`, `R_th_ch=0.083 K/W`, `R_th_ha=0.06 K/W`), Table 3 Bayerer parameters (`A=9.34e14`, `beta1=-4.416`, `beta2=1285`, `beta3=-0.463`, `beta4=-0.716`, `beta5=-0.761`, `beta6=-0.5`), MC ±20% (3-sigma) propagation, separates 5–10 yr commercial warranty from 10.5–15.2 yr physical $B_{10}$ life.
- **Alavi et al. (2024), *Heliyon* 10:e25839** (pp. 5–8): Modified SKiM63 & H4 inverter reliability (`FGH40T70SHD`: `R_th(jc)=0.56 K/W`, `A=3.4368e14`, `ar=0.29`, `Ea=0.06606 eV`) — parameterized separately and never mixed with Bayerer constants.
- **Fan et al. (2026), *IJEPES* 174:111518** & **ASTM E1049-85**: Rainflow thermal hysteresis counting and cycle weight accumulation (`0.5` / `1.0`).
- **IEC 60076-7 (2018)** *(Achour 2026 Eq. 12; Ramirez 2025 p. 5)*: Top-oil & hot-spot dynamic ODEs, thermally upgraded cellulose $T_{\text{ref}}=110^\circ\text{C}$ vs Kraft $98^\circ\text{C}$, absolute Kelvin Arrhenius ageing rate.
- **Ledro et al. (2026) & Wang et al. (2026) & Terkes et al. (2026)**: Partial-discharge Coulomb counting `SOH_Q`, 2-RC ECM + EKF SOC, bidirectional BESS capability envelope, Particle-Filter linear trajectory RUL.

### 3.2 Core Deterministic Mathematical Relationships

- **Three-Phase AC & Conversion Efficiency (`engineering/analytics_engine.py`, `engineering/models.py`):**
  $$S = \sqrt{P^2 + Q^2} \quad [\text{kVA}], \qquad PF = \frac{P}{S}, \qquad \eta(t) = \frac{P_{AC}(t)}{P_{DC}(t)} \times 100\% \;\; (\text{valid only for } P_{DC} > 1.0\text{ kW})$$
- **PV Array NOCT Physics Baseline:**
  $$T_{\text{cell}} = T_{\text{amb}} + \frac{NOCT - 20}{800} G, \qquad P_{\text{exp}} = \frac{G \cdot A_{\text{rack}} \cdot \eta_{\text{nom}}}{1000} \left[1 + \gamma (T_{\text{cell}} - 25)\right]$$
- **Constrained Derating (Strictly Separate from Ageing, `engineering/derating.py` & `capability.py`):**
  $$D(t) = \max\left(0, \; 1 - \frac{P_{\text{actual}}(t)}{P_{\text{expected}}(t)}\right) \times 100\% \quad (\text{comparable daytime intervals } P_{\text{expected}} \ge 2.0\text{ kW})$$
  *Negative $D(t)$ ($P_{\text{actual}} > P_{\text{expected}}$) is never treated as physical derating; exceedance counts/ratios are tracked separately as reference-bias / over-performance candidates.*
- **Thermal Balance & Junction Rise (`engineering/analytics_engine.py`, `engineering/inverter.py`):**
  $$\Delta T_{j-a} = T_j - T_a, \qquad \Delta T_{j-h} = T_j - T_h, \qquad \Delta T_{h-a} = T_h - T_a, \qquad C_i \frac{dT_i}{dt} = P_i(t) - \sum_j \frac{T_i - T_j}{R_{ij}}$$
- **Bayerer-Miner Semiconductor Fatigue & System Bottleneck:**
  $$N_f = A (\Delta T_j)^{\beta_1} \exp\left(\frac{\beta_2}{T_{j,\min} + 273.15}\right) t_{\text{on}}^{\beta_3} I_B^{\beta_4} V_C^{\beta_5} D^{\beta_6}, \qquad D_{\text{Miner}}(t) = \sum_k \frac{n_k}{N_{f,k}}$$
- **Universal Statistics & Elapsed-Time OLS Slope:**
  $$IQR = Q_3 - Q_1, \qquad MAD = \text{median}(|x_i - \tilde{x}|), \qquad b = \frac{\sum (t_i - \bar{t})(y_i - \bar{y})}{\sum (t_i - \bar{t})^2} \; [\text{unit/day}]$$

---

## 4. Component EOL vs Commercial Warranty Registry (`engineering/eol_registry.py`)

`EOL_REGISTRY_VERSION = "2.0.0"` maintains `12` component-level EOL rules strictly decoupled from vendor warranty terms (`WARRANTY_VS_EOL_POLICY`):
- **PV Inverter:** IGBT fatigue (`EOL-PV-IGBT-001`, $D_{\text{Miner}} \ge 1.0$, $\Delta V_{ce} \ge +5\%$), DC-link capacitor ($C/C_0 \le 0.80$ or $ESR \ge 2\times$), cooling fan ($R_{\text{th},h-a} \ge 1.35\times$). OEM warranty (`5–10 yr`) never establishes physical EOL.
- **Power Transformer:** Cellulose insulation life loss (`EOL-TRF-CELLULOSE`), oil moisture/DGA limits.
- **BESS:** Capacity cutoff $SOH_Q \le SOH_{\text{EOL}}$ (`65%` Ledro / `70%` NASA 18650 cells / `50–60%` SLB vs first-life). Vendor `70–80%` guarantees never overwrite physical EOL thresholds.

---

## 5. Multi-Resolution Analytics, Heatmaps, Severity & Anomaly Requirements

### 5.1 Universal Time-Resolution Aggregation (`hourly`, `daily`, `weekly`, `monthly`)
Every server-side time bucket reports valid count, missing count, coverage %, timezone (`UTC`), aggregation rule (no silent zero/linear interpolation), Mean, Median, Min, Max, Std, Q1, Q3, IQR, MAD, OLS slope, and MAD-based outlier count ($|x - \tilde{x}| / (1.4826 \cdot MAD) > 3.5$).

### 5.2 Eight Required Temporal & Cross-Signal Heatmaps
1. **Inverter × Hour-of-Day Derating Heatmap**
2. **Inverter × Day-of-Week Efficiency Heatmap** *(explicitly `UNAVAILABLE` unless $P_{DC}$ present)*
3. **Inverter × Hour-of-Day Temperature Heatmap** (Ambient $T_a$ / IGBT $T_j$ selector)
4. **Inverter × Anomaly Occurrence Heatmap**
5. **Inverter × Persistent Anomaly Heatmap**
6. **Signal Correlation Heatmap** (`Pearson r` & `Spearman rho` toggle)
7. **Feature-Impact (SHAP Mean $|SHAP|$ across Inverters/Models) Heatmap**
8. **Missing-Data & Signal-Quality Deficit Heatmap** *(plus preserved Date × Hour & Inverter × Time fleet series)*

### 5.3 Eight-Class Persistent Change & Anomaly Taxonomy
`SINGLE_POINT_OUTLIER`, `SHORT_DURATION_ANOMALY`, `REPEATED_ANOMALY`, `PERSISTENT_ABNORMAL_CONDITION`, `SUDDEN_REGIME_CHANGE` (CUSUM `h=5.0, k=0.5`), `GRADUAL_TREND_CHANGE` (EWMA `alpha=0.2`), `POSSIBLE_DEGRADATION_PATTERN` (derating run $L \ge 6$ with $>15\%$), and `SENSOR_FAULT_OR_DQ_ISSUE` (stuck zero-variance active sensor).

### 5.4 Governed Severity Assessment (`v1.0.0`, `configs/thresholds.yaml`)
Provisional screening score weighted across available indicators only (no silent zero-fill on missing channels): Derating `0.30`, Efficiency Drop `0.20`, MAD Anomaly Frequency `0.20`, Data-Quality Deficit `0.15`, Peak Thermal Excursion `0.15`. Exposes classification tier (`Normal`, `Watch`, `Warning`, `Critical`), weight coverage %, confirmation status (`PROVISIONAL_PARTIAL_INPUTS` vs `CONFIRMED`), and threshold policy justification.

---

## 6. SHAP Explainability & Constrained Counterfactual Architecture

### 6.1 Explainer Compatibility Rules (`engineering/shap_engine.py`)
- **Tree Ensembles (`RandomForest`, `ExtraTrees`, `GradientBoosting`, `HistGradientBoosting`, `XGBoost`, `LightGBM`, `CatBoost`):** Native `shap.TreeExplainer` using exact interventional/tree-path perturbations (`check_additivity=False` handled safely for multi-stage models).
- **Linear Models (`LinearRegression`, `Ridge`):** `shap.LinearExplainer` with background sample from training/evaluation distribution.
- **Kernel / Unpaired Models (`GPR`, `SVR`, or Hybrid Physics+ML):** Residual/surrogate attribution via bounded `shap.KernelExplainer` on sampled background (`n <= 60`) with explicit runtime & approximation disclosure.
- **Unsupported / Unavailable Inputs:** Explicitly withheld with reason if model artifact is missing, `DEPRECATED`, or SHA-256 verification fails.

### 6.2 Anomaly-to-Parameter Investigation & Non-Causality Guard
- Every SHAP report computes Global Mean $|SHAP|$, Local Waterfall/Force attributions for the worst anomaly/derating timestamp, Dependence pairs (`feature_value` vs `shap_value`), and **Constrained Counterfactual Scenarios**.
- **Strict Non-Causality Statement:** SHAP quantifies a model's prediction attribution, *not* physical root cause. Counterfactual scenarios perturb only controllable/operating features within physical & dataset bounds (e.g., ambient/reactive stress windows vs non-controllable irradiance), check engineering constraint plausibility (e.g., $\Delta T_{j-a}$ rise consistency, $S=\sqrt{P^2+Q^2}$ rating), distinguish `{Model Explanation, Engineering Hypothesis, Counterfactual Scenario, Diagnostic Check}`, and prohibit automated setpoint actuation.

---

## 7. LangGraph 10-Role / 16-State Investigation Topology (`agents/orchestrator.py`)

`Data Input → Supervisor/Orchestrator → Data Intelligence (Agent 1) → Sensor Reliability (Agent 2) → Operating Context (Agent 3) → Asset & Model Applicability (Agent 4a) → Engineering Investigation & Capability (Agent 4b) → ML Model Selection & Forecasting (Agent 4c) → Evidence Verification & 6-Gate CPDU (Agent 5) → SHAP Explanation & Parameter Investigation (Agent 5b / SHAP) → Health, Ageing & RUL Assessment (Agent 6a) → Report Generation & Human Review (Agent 6b) → COMPLETED / ABSTAINED / FAILED`.

- **Zero-LLM-Arithmetic Policy:** Numerical calculations execute exclusively inside deterministic Python engines and `@tool` wrappers.
- **6-Gate CPDU Rule:** Persistent degradation alerts open ONLY when model applicability holds, context is normalized, sensor quality $Q_t \ge 0.7$, persistence $P_t \ge 0.5$, residual exceedance $|e_t| > z_{\text{thresh}}$, and uncertainty bounds do not collapse confidence.

---

## 8. Verified Model Leaderboard Summary (Tracked Without Leakage)

- **PV Track A (`zenodo_17775544`, `ac_power_kw`, `MEASURED_PUBLIC`):**
  - Chronological MAE Top Models: Gradient Boosting (`0.9657 kW`), LightGBM (`0.9821 kW`), Extra Trees (`0.9895 kW`), CatBoost (`0.9915 kW`), HistGradientBoosting (`0.9938 kW`), PatchTST (`1.2006 kW`).
  - Best Cross-Inverter Leave-One-Inverter-Out (`LOIO`): **Hybrid Physics + ML Residual (`0.6259 kW` MAE)** vs pure trees (`1.03–1.41 kW`).
- **PV Track B (`synthetic_pv_benchmark`, `junction_temp_c`, `SYNTHETIC_PROXY`):** Uncoupled from Track A (`OLS/Ridge 1.74 °C` MAE; thermal pipeline verification only).
- **Transformer (`ETTh2`, `top_oil_temp_c`):** Best model `iTransformer` (`7.46 °C` MAE, `R²=+0.2126`). Oil temp alone cannot predict transformer RUL.
- **BESS (`NASA PCoE 22964185`, strict `LOBO`):** Particle Filter RUL (`MAE=28.78 cycles`, `RMSE=54.48 cycles`, right-censored awareness on `B0007`).

---

## 9. Governance, Security & Acceptance Criteria

- **Zero Hardcoding Audit (`audit/zero_hardcoding_scan.py`):** All operational limits, thresholds, model selections, severity boundaries, and UI metrics derive dynamically from `configs/*.yaml`, `engineering/registry.py`, or SQLite/PostgreSQL persistence (`unjustified_hardcoding == 0`).
- **Security Controls:** PBKDF2-SHA256 authentication, JWT RBAC (`Viewer < Reliability Engineer < Lead Reviewer < Platform Administrator`), strict `PRAGMA foreign_keys=ON`, pre-load SHA-256 artifact checksum verification, hard block on `DEPRECATED` artifacts, and API filesystem-path redaction.
- **Acceptance Criteria:**
  1. Only two authoritative Markdown files (`README.md`, `AEGIS_PRD.md`) remain among repository documentation (third-party `data/external/` docs preserved untouched).
  2. Main `/` dashboard opens on **Fleet-Wide Asset Intelligence** covering all registered inverters (`All Assets`), with 23-column sortable/filterable fleet comparison table, dynamic fleet KPIs, and 14+ fleet comparison visualizations while retaining all existing charts.
  3. All 8 heatmaps, expanded derating/efficiency/thermal/$\Delta T_{j-a}$/electrical ($P, Q, S, PF$) analytics, 8-class anomaly explorer, SHAP & Counterfactual workspace (`/shap-explainability`), and LangGraph SHAP node operate end-to-end with real backend computations.
  4. All existing and newly added pytest tests, AST zero-hardcoding check, Next.js production build, and live headless Chrome verification pass with zero errors.

