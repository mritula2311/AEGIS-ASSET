# PREDICTION MODEL COMPARISON — CLASSICAL, PHYSICS, HYBRID, DL & PINN

**Source:** `data/manifests/multi_asset_experiments_report.json` + Model Registry (`59` persisted cards across measured Track A & synthetic Track B, strictly isolated).

---

## 1. Track A — PV Inverter AC Power (`Zenodo 17775544`, `MEASURED_PUBLIC`, `67,096` rows)

| Model | Family | Chrono MAE (kW) | Chrono RMSE (kW) | Chrono R² | Unseen-Inverter LOIO MAE (kW) | Notes |
|---|---|---:|---:|---:|---:|---|
| **Gradient Boosting** | Classical Tree | **0.9657** | 1.6141 | 0.8618 | 1.1494 | Best single-site chronological MAE |
| **LightGBM** | Classical Tree | 0.9821 | 1.6138 | **0.8619** | 1.1071 | Strong speed/accuracy balance |
| **Extra Trees** | Classical Ensemble | 0.9895 | 1.6699 | 0.8521 | 1.0347 | Competitive tree ensemble |
| **CatBoost** | Classical Boosting | 0.9915 | 1.6396 | 0.8574 | 1.1422 | Stable categorical handling |
| **HistGradientBoosting** | Classical Boosting | 0.9938 | 1.6431 | 0.8568 | 1.1076 | Fast regularized boosting |
| **XGBoost** | Classical Boosting | 0.9993 | 1.6402 | 0.8573 | 1.4088 | Overfits single-inverter scaling in LOIO |
| **Quantile GB (80% PI)** | Uncertainty Quantile | 1.0108 | 1.6366 | 0.8579 | — | `83.65%` empirical 80% coverage |
| **Random Forest** | Classical Ensemble | 1.0239 | 1.7221 | 0.8427 | 1.1032 | Baseline bagged ensemble |
| **Hybrid (Physics + ML Residual)** | **Physics + ML** | 1.1784 | 1.8680 | 0.8149 | **0.6259** | **Best unseen-inverter LOIO (`0.6259 kW`)** |
| **Split Conformal HistGB** | Conformal UQ | 1.1976 | 1.7801 | 0.8319 | — | `84.74%` empirical 90% coverage |
| **PatchTST** | AI Transformer | 1.2006 | **1.6101** | 0.8585 | — | Best sequence DL model |
| **Gaussian Process Regression** | Kernel UQ | 1.2123 | 1.7800 | 0.8320 | 1.0330 | `90.80%` empirical 95% coverage |
| **Vanilla Transformer** | AI Transformer | 1.2322 | 1.6341 | 0.8542 | — | `38,449` params |
| **PV Array Physics Baseline** | **Physics** | 1.2376 | 1.8547 | 0.8176 | 1.3144 | Zero trainable weights |
| **SVR (RBF)** | Kernel Regression | 1.3409 | 1.9674 | 0.7947 | 1.3494 | Higher runtime overhead |
| *(Informer / Autoformer / FEDformer / TFT / iTransformer / LSTM / PINN)* | DL / PINN | `1.2459–1.5640` | `1.6985–2.0897` | `0.7616–0.8425` | — | Full 10-model table in `AI_TRANSFORMER_ARCHITECTURE_COMPARISON.md` |

## 2. Track B — PV Synthetic Thermal & Fault Benchmark (`SYNTHETIC_PROXY` — Never Mixed with Track A)
- Evaluates `33` registered Track B models on `synthetic_pv_benchmark` (`12,000` synthetic rows) to test heatsink/junction regression pipelines, injected stuck/drift sensor scenarios, and fault classification (`XGB/RF`). Results strictly verify **software & pipeline behaviour**, NOT real-world field semiconductor accuracy.

## 3. Power Transformer Top-Oil Forecast (`ETTh2`, `MEASURED_PUBLIC`, `17,420` hourly rows)
- **Best Overall:** **iTransformer** (`MAE=7.4645 °C`, `RMSE=9.4655 °C`, `R²=+0.2126`) followed by **Vanilla Transformer** (`7.6465 °C`), **PatchTST** (`7.8491 °C`), **LSTM** (`7.9723 °C`), **CNN-LSTM** (`8.0522 °C`), **TFT** (`8.1747 °C`), and **Informer** (`8.1908 °C`).
- **Physics & Classical Baselines:** **Quadratic Load Baseline** (`MAE=9.0455 °C`, `R²=+0.0124`) outperforms every static tabular ML regressor (`HistGB 9.1941 °C` `R²=-0.2088`, `XGB 9.2857 °C`, `GPR 9.3974 °C`, `GB 9.4133 °C`, `RF 9.7835 °C`, `Ridge 10.4628 °C`) because static 1-step tabular features cannot capture summer-winter baseline drift when `ambient_temp_c` is absent from `ETTh2`.

## 4. BESS Cell SOH (`NASA PCoE Zenodo 22964185`, `MEASURED_PUBLIC`, Strict `LOBO`)
| Model | LOBO Mean Cell MAE (%) | Aggregate RMSE (%) | Aggregate R² |
|---|---:|---:|---:|
| **Gaussian Process Regressor** | **0.2956** | **0.3713** | **0.9986** |
| **Coulomb Duration Physics Baseline** | 0.5640 | 0.6723 | 0.9954 |
| **Ridge Regression** | 0.6147 | 0.7499 | 0.9943 |
| **Gradient Boosting** | 1.4722 | 2.0406 | 0.9578 |
| **HistGradientBoosting** | 1.6163 | 2.2544 | 0.9485 |
| **XGBoost** | 1.7040 | 2.2821 | 0.9472 |
| **Random Forest** | 1.7654 | 2.4228 | 0.9405 |

