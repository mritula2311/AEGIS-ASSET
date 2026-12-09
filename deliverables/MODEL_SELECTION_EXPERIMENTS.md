# AEGIS Multi-Asset Model Selection Experiments

**Classification:** `Executed` & `Experimentally validated` on public measured datasets (`zenodo_17775544`, `transformer_etth2`, `bess_nasa_22964185`) plus isolated `SYNTHETIC_PROXY` track (`synthetic_pv_benchmark`). Zero mixing across tracks or asset classes.

## 1. PV Inverter Track A (`zenodo_17775544`, `MEASURED_PUBLIC`, Target: `ac_power_kw`)
| Model ID | Category | Chronological MAE (kW) | RMSE (kW) | R² | LOIO Mean MAE (kW) |
|---|---|---:|---:|---:|---:|
| `zenodo_17775544__catboost_regressor` | ML Regression | 0.9915 | 1.6396 | 0.8574 | 1.1422 |
| `zenodo_17775544__conformal_histgb` | Uncertainty Quantification | 1.1976 | 1.7801 | 0.8319 | — |
| `zenodo_17775544__elasticnet_regressor` | ML Regression | 1.4698 | 2.0143 | 0.7848 | 1.4484 |
| `zenodo_17775544__et_regressor` | ML Regression | 0.9895 | 1.6699 | 0.8521 | 1.0347 |
| `zenodo_17775544__gb_regressor` | ML Regression | 0.9657 | 1.6141 | 0.8618 | 1.1494 |
| `zenodo_17775544__gpr_regressor` | Probabilistic ML | 1.2123 | 1.78 | 0.832 | 1.033 |
| `zenodo_17775544__gru_dl` | Temporal Deep Learning | 1.4997 | 2.1265 | 0.7545 | — |
| `zenodo_17775544__histgb_regressor` | ML Regression | 0.9938 | 1.6431 | 0.8568 | 1.1076 |
| `zenodo_17775544__hybrid_residual` | Hybrid Physics-ML | 1.1784 | 1.868 | 0.8149 | 0.6259 |
| `zenodo_17775544__lasso_regressor` | ML Regression | 1.4697 | 2.0292 | 0.7816 | 1.4536 |
| `zenodo_17775544__lightgbm_regressor` | ML Regression | 0.9821 | 1.6138 | 0.8619 | 1.1071 |
| `zenodo_17775544__linear_regressor` | ML Regression | 1.4819 | 2.0201 | 0.7836 | 1.4482 |
| `zenodo_17775544__lstm_dl` | Temporal Deep Learning | 1.4479 | 2.0947 | 0.7618 | — |
| `zenodo_17775544__ols_regressor` | ML Regression | 1.482 | 2.0202 | 0.7836 | 1.4483 |
| `zenodo_17775544__patchtst_dl` | Temporal Deep Learning | 1.4199 | 1.9763 | 0.788 | — |
| `zenodo_17775544__physics_baseline` | Physics Baseline | 1.2376 | 1.8547 | 0.8176 | 1.3144 |
| `zenodo_17775544__quantile_gb` | Uncertainty Quantification | 1.0108 | 1.6366 | 0.8579 | — |
| `zenodo_17775544__rf_regressor` | ML Regression | 1.0239 | 1.7221 | 0.8427 | 1.1032 |
| `zenodo_17775544__svr_regressor` | ML Regression | 1.3409 | 1.9674 | 0.7947 | 1.3494 |
| `zenodo_17775544__tcn_dl` | Temporal Deep Learning | 1.5474 | 2.2095 | 0.735 | — |
| `zenodo_17775544__transformer_dl` | Temporal Deep Learning | 1.3278 | 1.8909 | 0.8059 | — |
| `zenodo_17775544__xgb_regressor` | ML Regression | 0.9993 | 1.6402 | 0.8573 | 1.4088 |

### PV Inverter Track A Selection Rationale
- Chronological fit leader: HistGB / Quantile GB (`MAE ~ 0.99-1.01 kW`).
- Unseen-inverter generalization leader (LOIO): `Hybrid (Physics + ML Residual)` (`loio_mean_mae = 0.6259 kW` vs pure tree LOIO `~1.10 kW`) because rack-area physical normalization avoids unscaled extrapolation across inverter sizes.
- High-irradiance regime holdout (`G >= 600 W/m²`): Ridge Regression MAE=2.9648 (R²=-0.6932), Random Forest MAE=2.3937 (R²=-0.0475), HistGradientBoosting MAE=2.2863 (R²=0.073)

## 2. Power Transformer (`transformer_etth2`, `MEASURED_PUBLIC`, Target: `top_oil_temp_c`)
| Model | Split | MAE (°C) | RMSE (°C) | R² | Bias (°C) | 90% Conformal Cov |
|---|---|---:|---:|---:|---:|---:|
| Quadratic Load Thermal Baseline | Chronological 80/20 | 9.0455 | 10.6304 | 0.0124 | -0.9161 | — |
| Ridge Regression | Chronological 80/20 | 10.4628 | 12.7971 | -0.4313 | 10.0439 | 0.6699 |
| Random Forest | Chronological 80/20 | 9.7835 | 12.6822 | -0.4057 | 8.7783 | 0.963 |
| Gradient Boosting | Chronological 80/20 | 9.4133 | 12.0289 | -0.2646 | 8.2941 | 0.9363 |
| HistGradientBoosting | Chronological 80/20 | 9.1941 | 11.7607 | -0.2088 | 8.0889 | 0.8651 |
| XGBoost | Chronological 80/20 | 9.2857 | 11.8614 | -0.2296 | 8.2041 | 0.9073 |
| Gaussian Process | Chronological 80/20 | 9.3974 | 11.9296 | -0.2438 | 8.2146 | 0.7755 |

- Summer seasonal regime holdout (HistGB): MAE=12.4928 °C, Bias=-11.8371 °C (demonstrates positive distribution shift when `ambient_temp_c` is absent from `ETTh2`).

## 3. BESS NASA PCoE (`bess_nasa_22964185`, `MEASURED_PUBLIC`, Strict LOBO SOH Target: `soh_pct`)
| Model | LOBO Mean Cell MAE (%) | Aggregate MAE (%) | RMSE (%) | R² | Physical Violations |
|---|---:|---:|---:|---:|---:|
| Gaussian Process | 0.2956 | 0.3041 | 0.3713 | 0.9986 | 0 |
| Coulomb Duration Physics Baseline | 0.564 | 0.5699 | 0.6723 | 0.9954 | 0 |
| Ridge Regression | 0.6147 | 0.6271 | 0.7499 | 0.9943 | 0 |
| Gradient Boosting | 1.4722 | 1.5005 | 2.0406 | 0.9578 | 0 |
| HistGradientBoosting | 1.6163 | 1.6505 | 2.2544 | 0.9485 | 0 |
| XGBoost | 1.704 | 1.7391 | 2.2821 | 0.9472 | 0 |
| Random Forest | 1.7654 | 1.788 | 2.4228 | 0.9405 | 0 |

### Anti-Leakage Selection Note
- Following our audit finding on Khoufi et al. (2026) (same-cell cycle leakage), BESS models were evaluated strictly via **Leave-One-Battery-Out (LOBO)** without `cycle_index` or `capacity_ah` leakage features.