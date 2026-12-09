# AEGIS Evidence Gate & CPDU (Context-Normalised Persistent Degradation Update) Specification

**Status Classification:** `Implemented`, `Executed`, and `Independently verified` (`engineering/cpdu.py` & `agents/orchestrator.py`).

---

## 1. Design Principle
**CPDU is strictly an evidence gate — NEVER a physical damage equation.**
Physical damage is computed exclusively by domain-validated equations (`Miner D(t)`, `IEC 60076-7 LOL`, or `BESS SOH fade`). CPDU decides whether observed deviations against context-conditioned expected behaviour warrant updating persistent degradation state $D_t$:

$$D_{t+1} = D_t + G_t \cdot \Delta D_t$$

## 2. Six Mandatory Gate Conditions ($G_t = 1$ iff ALL hold)

| Gate Condition | Formulation | Default / Policy Boundary | Purpose |
|---|---|---|---|
| **1. Context-Conditioned Residual** | $|z_t| = |y_t - \hat{y}_t| / \hat{\sigma}_{\text{MAD},t} > z_{\text{thresh}}$ | `z_thresh = 2.5` (rolling robust MAD scale) | Detects departures relative to ambient/irradiance/load context |
| **2. Persistence Fraction** | $P_t = \frac{1}{W}\sum_{k=t-W+1}^t \mathbb{I}(|z_k| > z_{\text{thresh}}) \ge P_{\min}$ | `W = 12` steps, `P_min = 0.50` | Suppresses transient cloud passages, switching spikes, and grid transients |
| **3. Sensor Reliability** | $Q_t \ge Q_{\min}$ | `Q_min = 0.70` (penalizes missingness, flatline stuck sensors, bound violations) | Prevents degraded sensors from triggering false degradation updates |
| **4. Operating-Regime Comparability** | `regime_comparable_mask[t] == True` | Daytime/rated minimum load floor | Prevents division amplification or out-of-envelope extrapolation |
| **5. Model Applicability** | `model_applicable == True` | Verified via `BaseAssetModule.check_model_applicability()` | Blocks state updates when required signals/parameters are missing |
| **6. Evidence Sufficiency** | `evidence_sufficient == True` | Sensor quality & sample support checks pass | Prevents updates on corrupted or incomplete investigation runs |

## 3. Terminal Evidence Classifications (`EVIDENCE_STATUSES`)
- `SUPPORTED`: Measured provenance, applicable models pass, $Q_t \ge Q_{\min}$, agreement within threshold, CPDU gate quiet.
- `SUPPORTED_WITH_LIMITATIONS`: Applicable models ran cleanly, but telemetry relies on `SYNTHETIC_PROXY` OR component RUL/thermal models were gated (`BLOCKED` / `NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`).
- `FURTHER_INVESTIGATION_REQUIRED`: CPDU gate opened ($G_t = 1$ sustained), inter-model disagreement $> 2.5$, or GPR epistemic std $> 4.5$.
- `INSUFFICIENT_EVIDENCE`: Sensor reliability $Q_t < Q_{\min}$ — triggers `supervisor_retry_gate` and abstains safely.
- `MODEL_NOT_APPLICABLE`: Zero eligible models match the dataset's signal/parameter schema.

