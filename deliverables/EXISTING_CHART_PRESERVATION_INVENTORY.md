# EXISTING CHART PRESERVATION INVENTORY

**Baseline Branch:** `ui-redesign-v4` (`7a7cd92`) | **Audit Method:** Automated AST/regex scan across all `frontend/src/app/**/page.tsx` components.
**Preservation Guarantee:** All **49** existing `<EChart>` components across **17** routes (including restored Overview historical charts) are preserved intact with zero removals or hidden functionality.

---

## 1. Complete Inventory of Existing Preserved Charts (`49` Instances)

| Page Route | Count | Preserved Chart Titles & Visualisations | Backend Data Source |
|---|---:|---|---|
| `/` ([page.tsx](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/frontend/src/app/page.tsx)) | 4 *(+4 restored)* | `PV Output Power & Horizon Forecast (<= NOW \| > NOW)`, `Derating Percentage & Conformal Uncertainty (> NOW)`, `ETTh2 Measured Top-Oil Temperature & Useful Load`, `NASA 18650 Cell SOH Trajectory` *(plus restoring `Estimated Power Loss Over Time`, `Irradiance / Ambient / Output Relationship`, `Derating Severity & Alert Timeline`, `Contributing Parameters`)* | `/api/v1/v4/asset-health-overview`, `/api/v1/v4/derating-forecast-series`, `/api/v1/overview` |
| `/performance` | 11 | `AC Active Power vs Time (kW) & Hybrid Expected`, `DC Bus Power & Conversion Efficiency (%)`, `Prediction Residuals (Actual - Hybrid Expected, kW)`, `Irradiance vs AC Power Characteristic Curve`, `Ambient Temperature (°C) vs AC Power (kW)`, `DC Voltage (V) & Current (A) Trajectory`, `AC Power Factor vs Time`, `Daily Energy Generation (kWh)`, `AC Power Output Distribution`, `Residual Distribution (CPDU)`, `Signal Correlation Heatmap` | `/api/v1/analytics/performance` |
| `/derating` | 2 | `Measured AC vs Derived Expected AC (<= NOW) & Predicted AC (> NOW)`, `Derating Percentage & Forward 90% Uncertainty Band (> NOW)` | `/api/v1/v4/derating-forecast-series`, `/api/v1/analytics/derating` |
| `/efficiency` | 4 | `Instantaneous Efficiency vs Reference Baseline (%)`, `Efficiency by AC Output Load Band`, `Efficiency vs Ambient Temperature (°C)`, `Efficiency vs IGBT Junction Temperature (°C)` | `/api/v1/analytics/efficiency` |
| `/thermal` | 2 | `IGBT Junction, Heatsink & Ambient Temperatures (°C)` *(withheld when unmeasured; SIMULATED-labeled on synthetic)*, `Thermal Swing Distribution (ASTM E1049-85 Rainflow Cycles)` | `/api/v1/analytics/thermal` |
| `/parameters` | 1 | `Selectable Dual-Axis Telemetry Comparison (${primarySig} vs ${secondarySig})` | `/api/v1/analytics/parameters` |
| `/assets/[assetId]` | 2 | `Actual vs Expected AC Power & Irradiance`, `Derating Percentage (%) & Ambient / Thermal Trajectory` | `/api/v1/assets/{assetId}` |
| `/model-lab` | 8 | `Holdout MAE & RMSE Comparison`, `R² Score & Leave-One-Inverter-Out (LOIO) MAE`, `PyTorch Temporal DL Validation MSE Learning Curves`, `Training Duration (s) vs Inference Latency (ms)`, `Feature Importance`, `Per-Inverter LOIO MAE`, `Operating Regime MAE`, `Backend Live Predictions vs Actuals` | `/api/v1/analytics/model-comparison`, `/api/v1/models/{id}/predict` |
| `/data-quality` | 2 | `Asset × Signal Missingness Heatmap (%)`, `Channel Reconstruction & CUSUM Drift` | `/api/v1/analytics/data-quality` |
| `/sensor-reliability` | 1 | `Per-Signal Missingness Ratio (%)` | `/api/v1/analytics/data-quality` |
| `/fault-analysis` | 1 | `Daytime Operating Regimes (Irradiance vs AC Power)` | `/api/v1/multi-asset/behaviour-discovery` |
| `/behaviour` | 2 | `Irradiance vs AC Power Operating Regimes`, `Ambient Temperature Sensitivity Bins` | `/api/v1/multi-asset/behaviour-discovery` |
| `/aegmo` | 2 | `Public Zenodo 17775544 Ablation`, `Synthetic Track C Ablation` | `/api/v1/aegmo` |
| `/reliability` | 1 | `Monte-Carlo ±1σ Sensitivity Tornado on PV Power Baseline (kW)` | `/api/v1/analytics/reliability` |
| `/inspection` | 2 | `Advisory Probability × Consequence Risk Matrix`, `Asset Inspection Priority Scores` | `/api/v1/analytics/inspection` |
| `/transformers` | 2 | `ETTh2 Top-Oil Temperature & High Useful Load`, `IEC 60076-7 Reference Scenario vs ETTh2 Tail` | `/api/v1/multi-asset/transformer-intelligence` |
| `/bess` | 2 | `Capacity Fade & Peak Temperature`, `EIS Impedance Growth (R_e & R_ct)` | `/api/v1/multi-asset/bess-intelligence` |

---

## 2. Structural Guarantee
- **Additive Integration Only:** All newly requested Time-Resolution (`Hourly/Daily/Weekly/Monthly`), OLS Trend, IQR/MAD Boxplots, Electrical Scatters (`S`, `PF`, `Q`, `V_dc`, `I_dc`), Expanded Thermal (`ΔT_IGBT`, `Th vs Tj`), Expanded Efficiency, Horizontal Rankings (Severity, Trend Slopes, Impacts), 4 Heatmaps (Inverter×Time, Correlation Pearson/Spearman, Date×Hour, Severity), and 8-Class Persistent Anomaly events are **added via structured Section 13 tabs alongside the preserved graphs above**.

