# AEGIS Uncertainty Calibration & Coverage Evaluation Report

| Asset Track | Method | Nominal Interval | Empirical Coverage | Mean Width / q_hat | Non-Exchangeability Note |
|---|---|---:|---:|---:|---|
| PV (`zenodo_17775544`) | Split Conformal HistGB | 90% | 0.8474 | 4.2797 kW | Temporal drift reduces coverage slightly from 90% to 84.7% |
| PV (`zenodo_17775544`) | GPR Epistemic Posterior | 95% | 0.908 | 5.6684 kW | Subsampled 600-pt kernel posterior |
| PV (`zenodo_17775544`) | Quantile GB | 80% | 0.8365 | 5.7638 kW | Quantile bounds without distribution-shift guarantee |
| Transformer (`ETTh2`) | Split Conformal (Ridge Regression) | 90% | 0.6699 | 26.208 °C | Wide interval under seasonal OT shift without `ambient_temp_c` |
| Transformer (`ETTh2`) | Split Conformal (Random Forest) | 90% | 0.963 | 52.1547 °C | Wide interval under seasonal OT shift without `ambient_temp_c` |
| Transformer (`ETTh2`) | Split Conformal (Gradient Boosting) | 90% | 0.9363 | 43.3615 °C | Wide interval under seasonal OT shift without `ambient_temp_c` |
| Transformer (`ETTh2`) | Split Conformal (HistGradientBoosting) | 90% | 0.8651 | 38.3076 °C | Wide interval under seasonal OT shift without `ambient_temp_c` |
| Transformer (`ETTh2`) | Split Conformal (XGBoost) | 90% | 0.9073 | 41.0724 °C | Wide interval under seasonal OT shift without `ambient_temp_c` |
| Transformer (`ETTh2`) | Split Conformal (Gaussian Process) | 90% | 0.7755 | 31.9336 °C | Wide interval under seasonal OT shift without `ambient_temp_c` |
| BESS SOH (`NASA PCoE`) | Split Conformal RF | 90% | 0.0975 | 4.2466 % | Early-vs-late cycle non-exchangeability degrades coverage under severe fade (`9.75%`) |
| BESS RUL (`NASA PCoE`) | Particle Filter Posterior | 90% | 0.333 | 39.0 cyc | Linear slope PF under-covers late knee-point acceleration |