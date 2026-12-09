# Deliverable 7 — Experimental Validation Plan (`Gate 8`)

Separated per asset class and validation hierarchy level (`1. Mathematical Verification` $\to$ `2. Unit Tests` $\to$ `3. Synthetic Controlled Tests` $\to$ `4. Public Measured Data` $\to$ `5. Independent Asset Holdout` $\to$ `6. Regime Holdout` $\to$ `7. Uncertainty Calibration` $\to$ `8. Robustness Perturbations`).

---

## 1. PV Inverter Validation Plan (`zenodo_17775544` + `synthetic_pv_benchmark`)
- **Level 1–2 (Math & Unit Tests):** Verify $P_{\text{dc}}$, $P_{\text{ac}}=\sqrt{3}V_{LL}I_L PF$, loss boundary ($P_{\text{dc}}-P_{\text{ac}} \ne P_{\text{IGBT}}$), Backward-Euler thermal RC solver stability over 300s steps, ASTM E1049-85 Rainflow cycle counts, Bayerer/Miner damage, capacitor technology gating, and 9-mechanism capability derating ($P^2+Q^2 \le S^2$).
- **Level 3 (`SYNTHETIC_PROXY` Track B):** Temperature regression (`LSTM/GRU/TCN/Transformer/PatchTST` + target scaling), stratified chronological fault classification (`XGB/RF` across fault regimes), and AEGMO B0–B8 ablation.
- **Level 4–8 (`MEASURED_PUBLIC` Track A, `67,096` rows):** Chronological 80/20 split (`AC power` prediction), Leave-One-Inverter-Out (`INV-1/2/3`), high-irradiance regime holdout ($G \ge 600\text{ W/m}^2$), Split Conformal 90% PI & Quantile 80% PI calibration, plus 5 robustness perturbations (20% missingness, 25% std Gaussian noise, +0.5 std drift, 50% stuck flatline, +2-step time shift).
- **Field IGBT RUL Validation Status:** `NOT_TESTABLE` (`Zenodo 17775544` measures AC power & meteorology only; lacks $T_j$, $R_{\text{th}}$, and failure tickets).

## 2. Power Transformer Validation Plan (`ETTh2` + IEC 60076-7:2018)
- **Level 1–2 (Math & Unit Tests):** Verify IEC 60076-7 differential hot-spot dynamics using Ramirez (2025) Table 1 parameters, exact Kelvin conversion in Arrhenius ($V(110^\circ\text{C})=1.0$), blocking without heat-run parameters, and refusal of cellulose RUL from top-oil temperature alone.
- **Level 4–8 (`ETTh2`, `17,420` hourly rows):** Chronological 80/20 & Summer peak regime holdout (`top_oil_temp_c` from 6 load vars), fair comparison of Quadratic Load Baseline, Classical ML, GPR, Vanilla Transformer, Informer, Autoformer, FEDformer, PatchTST, TFT, iTransformer, PINN, Conformal UQ, and 5 robustness checks.
- **Insulation RUL Validation Status:** `NOT_TESTABLE` (`ETTh2` contains no DP, furan, moisture, DGA, or physical EOL labels; horizon surrogate rejected).

## 3. BESS Validation Plan (`Zenodo 22964185` NASA PCoE 4 Cells)
- **Level 1–2 (Math & Unit Tests):** Verify partial-discharge Coulomb counting ($\le 0.5\text{ C}$, $\Delta SOC \ge 3\%$), 2-RC ECM + EKF SOC residual & chemistry mismatch rejection (`BLOCKED_CHEMISTRY_MISMATCH`), BMS capability Eq. (18), and strict PCS separation (`NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT`).
- **Level 4–8 (`MEASURED_PUBLIC`, `636` cycles across `B0005, B0006, B0007, B0018`):** Strict **Leave-One-Battery-Out (LOBO)** SOH estimation without `cycle_index` or `capacity_ah` leakage, early-vs-late cycle Split Conformal UQ, robustness checks, and **true forward-simulation RUL validation** against observed `70% SOH_EOL` (`1.40 Ah`) crossings on `B0005, B0006, B0018` (with right-censoring flagged on `B0007`).

