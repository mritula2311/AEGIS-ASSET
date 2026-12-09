# 4. Machine-Learning & Leakage Validation Audit (`ML_VALIDATION_AUDIT.md`)

**Source Audited:** `training/train_models.py`, `training/independent_validation.py`, `REPRODUCED_MODEL_LEADERBOARD.csv` | **Verdict:** **PARTIAL**

## 1. Independent Reproduction & Leaderboard Summary
All **59** registered model artifacts (`26` Track A Zenodo `ac_power_kw`, `33` Track B Synthetic `junction_temp_c`/`scenario_label`) reloaded cleanly and matched saved `.card.json` metrics within tolerance (`failed_reload = 0`, `card_metric_mismatches = 0`).

### Top Reproduced Models — Track A (`zenodo_17775544`, `ac_power_kw`, `MEASURED_PUBLIC`, `N_test=13,420`)
| Model ID | Card MAE (kW) | Repro MAE (kW) | Repro RMSE (kW) | Repro R² | Repro Bias (kW) | LOIO Mean MAE (kW) | INV-1 / INV-2 / INV-3 Test MAE | Regime MAE (`<100 / 100-500 / >=500`) |
|---|---|---|---|---|---|---|---|---|
| `gb_regressor` | 0.9657 | **0.9749** | 1.6697 | **0.8521** | +0.1254 | 1.1494 | 1.182 / 1.149 / 0.592 | 0.207 / 1.531 / 1.010 |
| `lightgbm_regressor` | 0.9821 | **0.9936** | 1.6762 | 0.8510 | +0.0877 | 1.1071 | 1.230 / 1.147 / 0.602 | 0.221 / 1.515 / 1.053 |
| `catboost_regressor` | 0.9915 | **0.9989** | 1.6786 | 0.8506 | +0.1320 | 1.1422 | 1.223 / 1.148 / 0.624 | 0.176 / 1.573 / 1.051 |
| `et_regressor` | 0.9895 | **0.9994** | 1.7165 | 0.8437 | +0.0899 | 1.0347 | 1.281 / 1.136 / 0.579 | 0.123 / 1.607 / 1.056 |
| `histgb_regressor` | 0.9938 | **1.0027** | 1.6954 | 0.8476 | +0.1043 | 1.1076 | 1.242 / 1.147 / 0.617 | 0.219 / 1.555 / 1.048 |
| `xgb_regressor` | 0.9993 | **1.0140** | 1.7038 | 0.8460 | +0.1382 | 1.4088 | 1.206 / 1.183 / 0.652 | 0.251 / 1.605 / 1.026 |
| `quantile_gb` (p50) | 1.0108 | **1.0201** | 1.6940 | 0.8478 | +0.0936 | — | 1.257 / 1.121 / 0.680 | 0.131 / 1.523 / 1.148 |
| `rf_regressor` | 1.0239 | **1.0331** | 1.7689 | 0.8340 | +0.1614 | 1.1032 | 1.307 / 1.194 / 0.597 | 0.120 / 1.659 / 1.097 |
| `hybrid_residual` | 1.1784 | **1.1804** | 1.8918 | 0.8102 | +0.0894 | **0.6259** | 1.502 / 1.306 / 0.730 | 0.214 / 1.961 / 1.175 |
| `conformal_histgb` | 1.1976 | **1.2026** | 1.8178 | 0.8248 | -0.1191 | — | 1.360 / 1.325 / 0.922 | 0.193 / 1.520 / 1.506 |
| `gpr_regressor` | 1.2123 | **1.2167** | 1.8003 | 0.8281 | -0.1458 | 1.0330 | 1.485 / 1.330 / 0.834 | 0.480 / 1.685 / 1.291 |
| `physics_baseline` | 1.2376 | **1.2387** | 1.8691 | 0.8147 | +0.8054 | 1.3144 | 1.341 / 1.296 / 1.079 | 0.098 / 2.003 / 1.330 |
| `ols_regressor` / `linear_regressor` | 1.4820 / 1.4819 | **1.4840** | 2.0372 | 0.7799 | +0.0771 | 1.4483 | 1.299 / 1.120 / 2.035 | 0.995 / 1.577 / 1.669 |

*(Complete 59-model table saved in `REPRODUCED_MODEL_LEADERBOARD.csv`.)*

## 2. Feature-Level Leakage Audit

| Feature | Source | Availability at Prediction Time | Leakage Risk | Decision |
|---|---|---|---|---|
| `irradiance_wm2`, `irradiance_ghi_wm2`, `ambient_temp_c`, `relative_humidity_pct`, `wind_speed_ms`, `cloud_cover_pct` | Meteorological API | Available (0.9% imputed via full-dataset median before split — minor) | LOW (minor pre-split median imputation at `train_models.py:282`) | **ACCEPT WITH FIX** (compute medians on `tr` only) |
| `rack_area_m2` | Asset config (`INV-1: 107.1, INV-2: 95.2, INV-3: 57.8`) | Available at inference; encodes discrete machine identity (`3` unique values) | MEDIUM (tree splits can memorize per-inverter scale in-distribution, degrades LOIO on unseen `INV-3`) | **KEEP AS PHYSICS PARAM** |
| `hour_utc`, `month_utc` | Derived from UTC timestamp | Always available | LOW (minor seasonal proxy if deployed across hemispheres) | **PASS** |
| `heatsink_temp_c`, `dc_power_kw`, `dc_voltage_v`, `dc_current_a`, `estimated_losses_kw`, `efficiency_pct`, `power_factor`, `grid_frequency_hz` (Track B `junction_temp_c`) | Synthetic telemetry | Available for contemporaneous $T_j$ nowcasting | LOW (same-step physical covariates; zero future target) | **PASS** |
| `power_ramp_kw` (Track B `junction_temp_c` & `zen_anom`) | `ac_power_kw(t) - ac_power_kw(t-1)` | Available when estimating `junction_temp_c(t)`, **NEVER** used in Track A `ac_power_kw` regression | NONE in Track A; LOW in Track B contemporaneous $T_j$ | **PASS** |
| `tj_lag_1`, `tj_rolling_std_6`, `temp_rise_c`, `delta_tj_6`, `damage_increment`, `cumulative_damage_pct` | Target-derived | Strictly blocked in `EXCLUDED_LEAKAGE_FEATURES` | Verified `0` occurrences across all 59 cards | **PASS** |
| `ac_power_kw` / `junction_temp_c` in Anomaly Detectors | Target telemetry | Intentional for unsupervised state monitoring | **CRITICAL IF REPURPOSED FOR FORECASTING** — valid only as current-state anomaly detectors | **PASS WITH SCOPE NOTE** |

## 3. Hybrid Model Investigation (`hybrid_residual`, Section 4.5)
- **Why Hybrid Beats Trees on LOIO (`0.6259` vs `1.03–1.41 kW`) and Spring/Summer Holdouts (`0.8089` / `0.985 kW`), Yet Trails in Chronological Holdout (`1.1804` vs `0.9749 kW`):**
  1. `INV-3` has roughly half the aperture (`57.8 m²`, `p95 = 6.46 kW`) of `INV-1` (`107.1 m²`, `p95 = 11.98 kW`) and `INV-2` (`95.2 m²`, `p95 = 10.78 kW`).
  2. Pure regression trees (`GB`, `XGB`, `RF`) trained without `INV-3` predict full `kW` from leaf values seen at `107.1`/`95.2 m²`, failing to extrapolate proportionally downward when `rack_area_m2 = 57.8` is outside their training split range! Linear models suffer even worse (`INV-3 MAE = 2.035 kW`).
  3. `Hybrid Residual` anchors predictions to `expected_pv_power_baseline(G, T_a, area)` (which scales linearly with `rack_area_m2`) and only fits the **small non-linear residual**.
  4. **Why it trailed on 80/20 Chronological (`1.1804` vs `0.9749 kW`):** On `May 1 – Jun 25`, `physics_baseline` exhibits a `+0.8054 kW` positive bias (`1.961 kW` MAE in `mid_irr_100_500`), likely from array orientation/soiling/clipping plus the `-4h` hourly Open-Meteo offset in June! Because `hybrid_residual` feeds `p_base` as a feature into a 140-iter HGB residual model trained on Nov–Apr, pure `GB`/`LightGBM` directly absorbs that local seasonal response marginally better (`MAE=0.975`), whereas `Hybrid` excels whenever **transferring to new machines or new seasons** (`Spring R²=0.9143`, `Summer R²=0.8699`, `LOIO MAE=0.6259`).
  - **Multi-Criteria Selection Assessment:** `Hybrid Residual` is scientifically defensible as preferred **generalization** model (`LOIO` + `Seasonal`), while `Gradient Boosting` / `LightGBM` have lower in-site error when training data covers the exact target inverter across seasons. Note: `agents/orchestrator.py:428-434` currently skips `hybrid_residual` silently if DB returns `hybrid_residual` before `physics_baseline`!

## 4. Validation & Finding Summary
- **Pre-split median imputation (`train_models.py:282`, `independent_validation.py:39`):** Computed on full `clean` dataset before 80/20 split (0.903% weather missingness). Notice strict post-split imputation (`REPRODUCED_MODEL_LEADERBOARD.csv`) shifted Zenodo MAE by `~0.008 kW` (`0.9657 -> 0.9749`).
- **Row-index boundary at `2024-05-01 16:25:00+00:00`:** `overlap_rows = 0`, yet `INV-1`/`INV-2` at `16:25` sit in train while `INV-3` at `16:25` sits in test because `_chronological_split` splits a 3-asset concatenated dataframe by row index rather than strict `timestamp < cutoff`!
- **Rolling-Origin CV:** Only **3-fold expanding window** is implemented in `_expanding_window_mae`; fixed sliding rolling-origin CV is not implemented.
- **Model Registry Limit / Defect Trace:**
  - `ML-01` **PARTIAL** — Full-dataset median before split (MEDIUM; fix: fit imputer strictly inside `tr`).
  - `ML-02` **PARTIAL** — Row-index split cuts across simultaneous timestamps at `2024-05-01 16:25:00` (LOW; fix: split by unique timestamp cutoff).
  - `ML-03` **PASS** — Hybrid LOIO/seasonal mechanism physically verified.
  - `ML-04` **PARTIAL** — `agents/orchestrator.py:428` order-dependent `hybrid_residual` execution (HIGH when DB iteration order changes; fix: compute baseline before ML loop).

