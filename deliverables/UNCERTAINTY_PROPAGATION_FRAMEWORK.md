# UNCERTAINTY PROPAGATION AND CALIBRATION FRAMEWORK

**Implementations:** [`engineering/inverter.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/inverter.py), [`engineering/bess.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/engineering/bess.py), [`training/experiments.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/training/experiments.py), [`training/temporal_dl.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/training/temporal_dl.py)
**Measured Calibration Report:** [`deliverables/UNCERTAINTY_CALIBRATION_REPORT.md`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/deliverables/UNCERTAINTY_CALIBRATION_REPORT.md)

---

## 1. Sources of Epistemic vs. Aleatoric Uncertainty Tracked in AEGIS
1. **Measurement & Sensor Uncertainty ($\sigma_{\text{sensor}}$):** Irradiance sensor drift, pyranometer-to-plane offset, shunt current noise, ADC quantization (`Q_t` reliability weighting).
2. **Parameter Uncertainty ($\theta \sim p(\theta)$):** Bayerer $A, \beta_1..\beta_6$ tolerances, thermal resistance $R_{\text{th}}$ assembly variation, IEC heat-run constant spreads ($\tau_o, \Delta\Theta_{H,R}$).
3. **Model & Epistemic Uncertainty:** Out-of-domain covariate shift captured via Gaussian Process posterior $\sigma_{\text{GPR}}(x_*)$, quantile regression non-crossing heads (`q10, q50, q90` in `TFTRegressor` & Quantile GB), and inter-model ensemble spread (`disagreement_mean`).
4. **Future Mission Profile Uncertainty ($\mathcal{M}_{t:\infty}$):** Seasonal irradiance, ambient heatwaves, and cycling load shifts in Monte Carlo forward simulation.

---

## 2. Implemented Propagation Methods
- **Split Conformal Prediction (`training/experiments.py`):** Evaluates nonconformity scores $|y_i - \hat{y}_i|$ strictly on chronological validation split (zero test-set calibration leakage) to derive finite-sample quantile $\hat{q}_{1-\alpha}$.
- **Non-Crossing Quantile Regression (`TFTRegressor` / `GradientBoostingRegressor(loss="quantile")`):** Minimizes Pinball loss across $\alpha \in \{0.10, 0.50, 0.90\}$ with structural softplus ordering `q10 <= q50 <= q90`.
- **Monte Carlo Parametric Propagation (`engineering/models.py`, `engineering/bess.py`):** Samples bounded parameter uncertainty distributions (`n >= 200` draws / `N=1000` particle-filter particles) to output `[p05, p50, p95]` life bounds.

---

## 3. Empirical Coverage Findings (Verified Under Temporal Distribution Shift)

| Track & Asset | Method | Nominal | Empirical Coverage | Mean Width | Observed Distribution-Shift Behaviour |
|---|---|---:|---:|---:|---|
| **PV (`17775544`)** | Split Conformal HistGB | `90%` | `84.74%` | `4.28 kW` | Mild seasonal drift trims finite-sample coverage from 90% to 84.7% |
| **PV (`17775544`)** | GPR Posterior | `95%` | `90.80%` | `5.67 kW` | Subsampled RBF+Matern posterior tracks out-of-distribution weather |
| **PV (`17775544`)** | Quantile GB | `80%` | `83.65%` | `5.76 kW` | Cleanly brackets 80% daytime variability |
| **Transformer (`ETTh2`)** | Split Conformal (XGB/RF/HistGB) | `90%` | `86.51% – 96.30%` | `38.3 – 52.2 °C` | Wide intervals honestly communicate uncertainty without `ambient_temp_c` |
| **BESS SOH (`NASA PCoE`)** | Split Conformal RF | `90%` | `9.75%` | `4.25 %` | Early-cycle calibration fails under late non-stationary capacity fade shift |
| **BESS RUL (`NASA PCoE`)** | Particle Filter (`Ledro 2026`) | `90%` | `33.30%` | `39.0 cyc` | Linear fade trajectory under-covers non-linear knee-point acceleration |

