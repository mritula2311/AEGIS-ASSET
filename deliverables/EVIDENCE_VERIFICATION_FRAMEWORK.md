# EVIDENCE VERIFICATION FRAMEWORK & CPDU SPECIFICATION

**Implementation:** [`engineering/cpdu.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/cpdu.py) & [`agents/orchestrator.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/agents/orchestrator.py) (`agent_5_evidence_gate`)
**Status:** `EXPERIMENTALLY_VALIDATED` (CPDU evidence gate unit tests + B0–B8 ablation scenarios).

---

## 1. Fundamental Evidence Invariant
**CPDU (Context-Normalised Persistent Degradation Update) is an evidence filter — NEVER a physical fatigue or chemical damage law.**
Physical damage is computed strictly by `Miner D(t)`, `IEC 60076-7 LOL`, or `BESS SOH_Q`. CPDU governs whether residual anomalies under reliable telemetry justify updating persistent alarm state $D_t$:
$$D_{t+1} = D_t + G_t \cdot \Delta D_t,\qquad G_t \in \{0, 1\}$$

---

## 2. Six Mandatory Gate Conditions (`G_t = 1` iff ALL 6 Pass)

| Gate Condition | Formulation | Policy Default | Prevents |
|---|---|---|---|
| **1. Contextual Residual** | $\|z_t\| = \|y_t - \hat{y}_t\| / \hat{\sigma}_{\text{MAD},t} > z_{\text{thresh}}$ | `z_thresh = 2.5` | False alarms during expected meteorological or load swings |
| **2. Temporal Persistence** | $P_t = \frac{1}{W}\sum_{k=t-W+1}^t \mathbb{I}(\|z_k\| > z_{\text{thresh}}) \ge P_{\min}$ | `W = 12` steps, `P_min = 0.50` | Single-sample switching spikes or brief cloud shadows |
| **3. Sensor Quality $Q_t$** | $Q_t \ge Q_{\min}$ (missingness, stuck flatlines, physical bounds) | `Q_min = 0.70` | Corrupted/stuck sensors generating spurious degradation alerts |
| **4. Regime Comparability** | `regime_comparable_mask[t] == True` | Daytime/rated load floor | Nighttime zero-division or out-of-domain extrapolation |
| **5. Model Applicability** | `BaseAssetModule.check_model_applicability()` | Asset + chemistry + signal schema | Applying mismatched asset/chemistry equations |
| **6. Evidence Sufficiency** | Signal provenance & minimum sample thresholds met | Config + runtime check | Drawing RUL conclusions from incomplete telemetry |

---

## 3. Five Formal Evidence Classifications (`EVIDENCE_STATUSES`)
1. `SUPPORTED`: Measured provenance (`MEASURED_PUBLIC` / `MEASURED_APPROVED_SITE_DATA`), eligible models executed, $Q_t \ge 0.70$, inter-model disagreement within bounds, CPDU gate quiet.
2. `SUPPORTED_WITH_LIMITATIONS`: Active models executed validly, but either track uses `SYNTHETIC_PROXY` OR component RUL/thermal physics cleanly abstained (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`).
3. `FURTHER_INVESTIGATION_REQUIRED`: CPDU gate opened persistently ($G_t = 1$), cross-model disagreement $> 2.5$, or GPR epistemic std $> 4.5$.
4. `INSUFFICIENT_EVIDENCE`: Sensor reliability $Q_t < 0.70$ — routes to `supervisor_retry_gate` and abstains cleanly.
5. `MODEL_NOT_APPLICABLE`: Schema/parameter mismatch leaves zero eligible predictive/physics models (`Zenodo 24791229` irradiance-only or unconfigured transformer DGA/RUL).

