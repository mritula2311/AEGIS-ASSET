# 6. Uncertainty Quantification Audit (`UNCERTAINTY_AUDIT.md`)

**Sources Audited:** `training/train_models.py:422-580`, `engineering/models.py:258-302`, `agents/orchestrator.py:585-650`, `audit_part2_ml_dl_uq.py` | **Verdict:** **PARTIAL**

## 1. Independent Interval Coverage & Width Reproduction

| Model | Track | Nominal | Overall Repro Cov | Overall Width | By Inverter Coverage | By Regime (`low / mid / high irr`) |
|---|---|---|---|---|---|---|
| `conformal_histgb` | Zenodo (`MEASURED_PUBLIC`) | **90%** | **84.88%** *(under-covers -5.12%)* | 4.28 kW (`q̂=2.14`) | INV-1: `82.46%`, INV-2: `79.95%`, INV-3: **`92.26%`** | `100.0%` / `80.29%` / `80.24%` |
| `gpr_regressor` | Zenodo (`MEASURED_PUBLIC`) | **95%** | **90.89%** *(under-covers -4.11%)* | 5.67 kW | INV-1: `86.97%`, INV-2: `88.52%`, INV-3: `97.22%` | `100.0%` / `79.99%` / `93.14%` |
| `quantile_gb` | Zenodo (`MEASURED_PUBLIC`) | **80%** | **83.60%** *(+3.60%)* | 5.76 kW | INV-1: `80.41%`, INV-2: `82.23%`, INV-3: `88.18%` | `75.46%` / `75.82%` / **`92.45%`** |
| `conformal_histgb` | Synthetic (`SYNTHETIC_PROXY`) | **90%** | **90.87%** | 7.63 °C (`q̂=3.82`) | `89.58% – 91.87%` | `90.76%` / `90.89%` / `91.30%` |
| `gpr_regressor` | Synthetic (`SYNTHETIC_PROXY`) | **95%** | **96.58%** | 9.39 °C | `95.42% – 97.50%` | `96.66%` / `96.20%` / `97.20%` |
| `quantile_gb` | Synthetic (`SYNTHETIC_PROXY`) | **80%** | **79.96%** | 5.71 °C | `77.29% – 84.17%` | `80.43%` / `79.37%` / `79.50%` |

## 2. Critical Technical Findings
1. **Conformal Exchangeability Assumption Validated Empirically:** Split Conformal (`cal_cut = 75%` fit / `25%` calibration strictly inside `X_tr_fit`, `0` test leakage) achieves calibrated `90.87%` coverage on stationary synthetic data, **but drops to `84.88%` overall (`79.95%` on INV-2, `80.24%` in high irradiance ≥500 W/m²)** on real Zenodo Spring/Summer holdout! Why: Winter→Summer seasonal distribution shift violates exchangeability, AND a single symmetric scalar `q̂ = 2.1398 kW` over-covers zero-output nighttime rows (`100%`) while under-covering high-power daytime regimes (`80.24%`) and larger `107.1 m²` racks (`INV-1/2`) vs `57.8 m²` (`INV-3`).
2. **GPR O(N³) Subsampling:** `gpr_regressor` is trained on a 600-point uniform chronological stride of `X_tr_fit` (not covering all seasonal extremes), causing `90.89%` test coverage (vs `95%` nominal) and `79.99%` coverage in mid-irradiance.
3. **CRITICAL ARCHITECTURAL GAP (`UQ-01` — Uncertainty Does Not Gate Agent 5 Decisions):** Look at `agents/orchestrator.py:435-450` and `585-650`: `agent_4` computes `gpr` `std` and `conformal_histgb` `q_hat` into `model_executions.uncertainty_json`, **HOWEVER `agent_5_evidence_gate` NEVER reads `uncertainty_json` (`q_hat`, `mean_std`, or OOD/CI-width thresholds)!** Evidence gating relies solely on `mean_q`, `applicable_models`, `cpdu_gate_open_any`, and `disagreement_mean > 2.5`. High predictive interval width or high GPR epistemic uncertainty (OOD inputs) does NOT trigger `FURTHER_INVESTIGATION_REQUIRED` or `INSUFFICIENT_EVIDENCE`!

## 3. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| UQ-01 | Prediction intervals computed & test untouched during calibration | **PASS** | `train_models.py:517-579` fits conformal base on 75% `tr`, calibrates `q_hat` on 25% `tr`; `X_te` untouched. | LOW | Implement adaptive/normalized conformal (Conformalized Quantile Regression) to fix heteroscedastic night vs daytime coverage. |
| UQ-02 | Coverage stratified by inverter & regime | **PASS (via Audit)** | Verified in `audit_part2_ml_dl_uq.py`; original cards lacked per-regime/per-asset PI coverage breakdowns. | LOW | Persist per-regime/per-asset PI coverage directly in `.card.json`. |
| UQ-03 | Distribution-shift / exchangeability documentation | **PASS** | Explicitly noted in `conformal_histgb` card `limitations` and empirically shown (`90.87%` -> `84.88%`). | INFORMATIONAL | Evaluate Adaptive Conformal Inference (ACI) under seasonal drift. |
| UQ-04 | Predictive uncertainty actively gates AEGMO Evidence Gate (`Agent 5`) | **FAIL** | `agents/orchestrator.py:585-649` ignores `uncertainty_json` (`gpr` `mean_std`, `conformal` `pi90_width`) completely! | HIGH | Wire `uncertainty_json` (OOD `gpr` `max_std` / interval width threshold) directly into `Agent 5` checks and `FURTHER_INVESTIGATION_REQUIRED` logic. |

