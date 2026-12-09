# 7. Anomaly & Fault Classification Audit (`ANOMALY_FAULT_AUDIT.md`)

**Sources Audited:** `training/train_models.py:651-818`, `engineering/models.py:471-504`, `audit_part4_deep_details.py` | **Verdict:** **FAIL (Fault Classifiers Split) / PARTIAL (Anomaly & Drift)**

## 1. Fault Classification Audit (`SYNTHETIC_PROXY` Only — 7 Registered Models)
- **Provenance & Class Balance (`synthetic_pv_benchmark`, `12,000` rows):**
  - `NORMAL`: `11,500` (`95.83%`), `COOLING_DEGRADATION`: `150` (`1.25%`), `DC_ARC_SIGNATURE`: `120` (`1.0%`), `GRID_DISTURBANCE`: `120` (`1.0%`), `SENSOR_DRIFT`: `110` (`0.92%`).
- **CRITICAL DEFECT DISCOVERED (`AF-01` — Zero Test-Fault Overlap in 80/20 Split):**
  Look at `_audit_part4_deep_details.json` (`clf_audit`):
  - **Train Split (`9,600` rows):** `NORMAL=9,220`, `COOLING_DEGRADATION=150`, `GRID_DISTURBANCE=120`, `SENSOR_DRIFT=110`, **`DC_ARC_SIGNATURE=0`**.
  - **Test Split (`2,400` rows):** `NORMAL=2,280`, **`DC_ARC_SIGNATURE=120`**, `COOLING_DEGRADATION=0`, `GRID_DISTURBANCE=0`, `SENSOR_DRIFT=0`.
  - **Consequence:** Every single classifier (`CatBoost`, `XGBoost`, `RF`, `ExtraTrees`, `GB`, `SVC`, `Logistic`) was tested on `DC_ARC_SIGNATURE`, a fault class it **NEVER saw in training**, while none of its 3 trained fault classes appeared in test!
  - **Reproduced Confusion Matrices:** On `120` actual test faults (`DC_ARC_SIGNATURE`), `CatBoost` / `XGBoost` / `RF` / `GB` predicted **`0/120` correctly** (`Recall = 0%`, `117` misclassified as `NORMAL`, `3` as `COOLING_DEGRADATION`), yet reported **`94.92% – 95.00% Accuracy`** purely because `2,280/2,400 = 95.0%` are `NORMAL`! Sklearn emitted `UserWarning: y_pred contains classes not in y_true` on all classifiers (`macro_f1 = 0.2318 – 0.4872`, with `ExtraTrees` `0.4872` solely from `F1(NORMAL)=0.974` + `0` over fewer predicted classes!).

## 2. Unsupervised Anomaly & Drift Detectors

| Detector | Dataset | Fault Recall (`TP / (TP+FN)`) | False-Positive Rate | Audit Finding |
|---|---|---|---|---|
| `IsolationForest` (`contamination=0.04`) | Synthetic | **7.40%** (`TP=37, FP=460`) | `4.00%` | Very poor recall on injected synthetic faults. |
| `LocalOutlierFactor` (`novelty=True`) | Synthetic | **59.60%** (`TP=298, FP=548`) | `4.77%` | Highest fault sensitivity among unsupervised detectors, high FP rate (`35.2%` precision). |
| `OneClassSVM` (`nu=0.04`) | Synthetic | **52.60%** (`TP=263, FP=627`) | `5.45%` | Moderate fault recall, `29.6%` precision. |
| `IsolationForest` | Zenodo `17775544` | N/A (unlabelled) | `4.07%` (`2,734` rows) | **Operational Realism Warning:** Flagged rows average `G = 708 W/m²`, `P_ac = 7.63 kW`, and `|ramp| = 1.20 kW` vs `0.27 kW` baseline — detecting **valid cloud transients**, NOT proven faults! |
| `CUSUM & EWMA` (`engineering/models.py:471`) | Both + Unit test | Step-shift verified | Threshold-dependent | Deterministic SPC (`sigma` floor `0.25`, `ewma_alpha=0.2`, `k=0.5, h=5.0`) works cleanly, flagged spikes/ramps in Zenodo raw series (`s_diff = x - median_24`). |

## 3. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| AF-01 | Fault classifier train/test split & multi-class evaluation | **FAIL** | Sequential 80/20 split put 100% of `DC_ARC_SIGNATURE` only in test and 3 other fault classes only in train; `0%` test fault recall behind `95%` accuracy (`_audit_part4_deep_details.json`). | **CRITICAL** | Re-design synthetic fault benchmark with recurring episodes across time or use event-grouped stratified CV so all classes appear in both train and test; report per-class PR-AUC and event-level detection delay. |
| AF-02 | Fault classifier provenance clearly marked `SYNTHETIC_PROXY` | **PASS** | Target provenance tagged `SYNTHETIC_PROXY`, limitations explicitly block field diagnosis claims. | LOW | None. |
| AF-03 | Unsupervised detectors (`IF`, `LOF`, `OCSVM`) train & persist | **PASS** | All 6 models across Tracks A & B reload cleanly. | LOW | None. |
| AF-04 | Anomaly realism & non-conflation with normal transients | **PARTIAL** | Zenodo `IsolationForest` flags mid-day cloud ramps (`|ramp|=1.20 kW`) and `LOF`/`OCSVM` have 4.8–5.5% FPR without CPDU persistence gating. | MEDIUM | Gate unsupervised flags behind context-normalized residuals + CPDU persistence `P_t`, not raw sensor space. |
| AF-05 | CUSUM & EWMA deterministic shift & change-point detection | **PASS** | Verified in `audit_part3_systems_and_negative.py` (`detect_drift_cusum_ewma` + LangChain tool). | LOW | Evaluate CUSUM/EWMA on *model residuals*, not only raw rolling-median differences in `train_models.py:740`. |

