# Deliverable 6 — AI & Deep Learning Model Comparison Report (`Gates 5–6`)

**Data & Validation Strictness:** Executed on identical leakage-free splits (`Chronological 80/20`, `LOIO` for PV inverters, `LOBO` for NASA BESS cells, and seasonal summer holdout for `ETTh2`). Zero target leakage; `sMAPE` instability near nighttime zero-PV power documented explicitly per Part 7.6.

---

## 1. AI Transformer, Deep Learning & PINN Formulations Compared

| Architecture | Mathematical / Attention Formulation | Sequence Length & Tokenization | Parameters (PV / ETTh2) | Optimal Industrial Fit & Limitations |
|---|---|---|---|---|
| **Vanilla Transformer Encoder** | Sinusoidal PE + Multi-Head Self-Attention `softmax(QK^T/sqrt(d_k))V` on time steps | `T=12`, per-step feature linear projection | `38,449` / `38,401` | Captures local temporal attention; quadratic `O(T^2)` in horizon; weak inductive bias on unseen asset scales |
| **PatchTST** *(Nie et al. 2023)* | Partitions `T=12` into `3` non-overlapping temporal patches (`patch_len=4`), attends across patches | `T=12`, `P=4`, `N_patches=3` | `39,745` / `39,553` | Best sequence DL model on PV Zenodo (`MAE=1.2006 kW`, `R²=0.8585`); smoothing patches aid noisy 5-min irradiance |
| **Temporal Fusion Transformer (TFT)** *(Lim et al. 2021)* | Variable Selection Softmax + `_GRN` Gated Residual Networks + LSTM encoder + MHA + monotonic non-crossing Pinball Quantiles `(q10, q50, q90)` | `T=12`, temporal gating + quantile heads | `41,373` / `41,259` | Provides joint native quantile intervals (`Pinball=0.4059 kW` PV), but requires static covariates for full static enrichment |
| **iTransformer** *(Liu et al. 2024)* | Transposes `(B, T, F) -> (B, F, T)`; embeds each physical variate's whole window as a token for cross-variate Self-Attention | `F` variate tokens of dim `T=12` | `38,977` / `38,929` | **Best Transformer & overall model on `ETTh2` (`MAE=7.4645 °C`, `R²=+0.2126`)** by learning multivariate `HUFL..LULL` coupling |
| **PINN** | MLP with compound loss `L_data + lambda_phys * mean(ReLU(-d_yhat / d_drive)^2)` via `torch.autograd.grad` | Concurrent last-step state + autograd penalty | `2,881` / `2,833` | Fastest DL inference (`2.24–2.59 ms`), guarantees nonnegative physical derivative penalty; simpler capacity under-fits complex diurnal lags |
| **CNN-LSTM** | 1D causal Conv (`k=3`) + LSTM | `T=12` | `16,689` / `16,593` | Compact hybrid sequential baseline (`MAE=1.2468 kW` PV) |
| **LSTM / GRU / TCN** | Recurrent gating & causal dilated 1D convs (`dilation=1,2,4`) | `T=12` | `16k–30k` | Standard temporal baselines (`Tcn` & `LSTM` fixed via target normalization & gap splitting) |

---

## 2. Quantitative Side-by-Side Comparison

### A. PV Inverter — `zenodo_17775544` (`MEASURED_PUBLIC`, Target: `ac_power_kw`)
| Model Family | MAE (kW) | RMSE (kW) | R² | sMAPE (%) | Notes / Other Metrics |
|---|---:|---:|---:|---:|---|
| **HistGradientBoosting (Tabular)** | **0.9938** | 1.6431 | 0.8568 | — | Best chronological point MAE (`LOIO=1.1076 kW`) |
| **Quantile GB (80% PI)** | 1.0108 | 1.6366 | **0.8579** | — | `80% PI Cov = 0.8365`, `Width = 5.7638 kW` |
| **Random Forest** | 1.0239 | 1.7221 | 0.8427 | — | `LOIO = 1.1032 kW` |
| **Hybrid (Physics + ML Residual)** | 1.1784 | 1.8680 | 0.8149 | — | **Best unseen-inverter LOIO (`0.6259 kW`)** |
| **Split Conformal HistGB** | 1.1976 | 1.7801 | 0.8319 | — | `90% PI Cov = 0.8474`, `q_hat = 2.1398 kW` |
| **PatchTST (AI Transformer)** | **1.2006** | **1.6101** | **0.8585** | 58.85% | Best sequence / DL model (`Params=39,745`) |
| **Vanilla Transformer Encoder** | 1.2322 | 1.6341 | 0.8542 | 61.78% | `Params=38,449` |
| **Physics PV Array Baseline** | 1.2376 | 1.8547 | 0.8176 | — | `LOIO = 1.3144 kW`, zero training parameters |
| **CNN-LSTM** | 1.2468 | 1.6994 | 0.8424 | 61.73% | `Params=16,689` |
| **Temporal Fusion Transformer (TFT)** | 1.2648 | 1.7176 | 0.8390 | 62.30% | `Pinball=0.4059 kW`, `80% Cov=0.6681` |
| **iTransformer** | 1.3181 | 1.7946 | 0.8242 | 57.44% | `Params=38,977` |
| **LSTM** | 1.3444 | 1.8446 | 0.8143 | 54.66% | `Params=30,193` |
| **PINN (Monotonic Physics Loss)** | 1.4588 | 1.9216 | 0.7984 | 64.72% | `Params=2,881`, `Inf=2.59 ms` |

*(Note: Nighttime near-zero AC power inflates `sMAPE` across all PV sequence models; evaluate `MAE`/`RMSE`/`LOIO` primarily.)*

### B. Power Transformer — `ETTh2` (`MEASURED_PUBLIC`, Target: `top_oil_temp_c`)
| Model | MAE (°C) | RMSE (°C) | R² | sMAPE (%) | Empirical Coverage / Notes |
|---|---:|---:|---:|---:|---|
| **iTransformer (Variate Attention)** | **7.4645** | **9.4655** | **0.2126** | **32.83%** | **Winner** — variable-wise attention handles multivariate load coupling |
| **Vanilla Transformer Encoder** | 7.6465 | 10.0013 | 0.1210 | 33.11% | `Params=38,401` |
| **PatchTST** | 7.8491 | 10.0613 | 0.1104 | 33.77% | `Params=39,553` |
| **LSTM** | 7.9723 | 10.3330 | 0.0617 | 34.01% | Temporal lag memory smooths seasonal offset |
| **CNN-LSTM** | 8.0524 | 10.3561 | 0.0575 | 34.38% | `Params=16,593` |
| **TFT** | 8.1747 | 10.5966 | 0.0132 | 34.58% | `Pinball=3.101`, `80% Cov=0.4532` (seasonal shift) |
| **Quadratic Load Thermal Baseline** | 9.0455 | 10.6304 | 0.0124 | — | Physics load² trend without ambient temperature |
| **HistGradientBoosting** | 9.1941 | 11.7607 | -0.2088 | — | Static tree struggles with missing `ambient_temp_c` seasonal drift |
| **PINN (Monotonic Physics Loss)** | 10.0137 | 12.3898 | -0.3490 | 39.69% | Low-capacity MLP over-constrained without ambient temp input |

### C. BESS — `NASA PCoE Zenodo 22964185` (`MEASURED_PUBLIC`, Strict LOBO SOH %)
| Model | LOBO Mean Cell MAE (%) | Aggregate RMSE (%) | R² | Justification Regarding Heavy DL/Transformers |
|---|---:|---:|---:|---|
| **Gaussian Process Regressor** | **0.2956** | **0.3713** | **0.9986** | Best unseen-cell SOH generalization + built-in uncertainty |
| **Coulomb Duration Physics Baseline** | 0.5640 | 0.6723 | 0.9954 | Parameter-transparent physics benchmark (`I * dt / Q_nom`) |
| **Ridge Regression** | 0.6147 | 0.7499 | 0.9943 | Low-variance linear baseline (`n=636` total cycles across 4 cells) |
| *AI Transformers (TFT/PatchTST/iTransformer)* | *Not Applied* | — | — | **Deliberately excluded:** `n=636` cycles across 4 cells violates capacity/data requirements (`Part 7.4`) |

---

## 3. Final Conditional Model Selection Matrix (`Gate 6`)
| Asset & Prediction Task | Recommended Primary | Physics & Simple Baselines | Uncertainty Method | Validation Basis & Key Limitation |
|---|---|---|---|---|
| **PV Inverter: AC Output Power** | **Hybrid Physics + ML Residual** (cross-asset LOIO) / **HistGB** (single-site chrono) / **PatchTST** (if contiguous sequences) | PV Array NOCT Physics Baseline (`MAE=1.24 kW`) | Split Conformal HistGB (`pi90=0.8474`) + Quantile GB (`pi80=0.8365`) | Validated on `67,096` measured rows; cannot diagnose internal IGBT `Tj` |
| **PV Inverter: IGBT Junction Temp** | *SYNTHETIC BENCHMARK ONLY* (`TransformerEncoder / GRU / Conformal HistGB`) | Steady/Dynamic N-node Cauer RC (`engineering/inverter.py`) | Split Conformal (`pi90=0.9087` on synthetic only) | **BLOCKED on field SCADA** unless heatsink NTC & RC params exist |
| **Power Transformer: Top-Oil Temp** | **iTransformer** (when multi-step load windows exist) + **IEC 60076-7 Dynamic Thermal** (when heat-run params exist) | Quadratic Load Baseline (`MAE=9.05 °C`) | Split Conformal RF (`pi90=0.9630` under shift) | Low `R²=0.2126` in `ETTh2` proves `ambient_temp_c` & prior oil state are needed; insulation RUL = `NOT_TESTABLE` |
| **BESS: Cell / Pack SOH & RUL** | **Gaussian Process Regressor** (`SOH_Q`) + **Particle Filter** (`RUL` @ verified `SOH_EOL`) | Partial-Discharge Coulomb Counting + 2-RC ECM/EKF | GP Posterior (`SOH`) + Particle Filter 90% PI (`RUL`) | Chemistry-isolated; early linear PF under-covers late knee-point acceleration (`33.3%` cov) |

