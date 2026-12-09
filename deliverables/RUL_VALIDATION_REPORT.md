# AEGIS Multi-Asset RUL Validation & Honest Abstention Report

## Summary Across All Three Asset Classes
| Asset Class | Dataset | Provenance | RUL Validation Status | Quantitative Summary |
|---|---|---|---|---|
| `PV_INVERTER` | `zenodo_17775544` | `MEASURED_PUBLIC` | `NOT_TESTABLE` | Zenodo 17775544 measures AC power and weather ONLY; zero field IGBT Tj, R_th, or failure/EOL labels exist. |
| `PV_INVERTER` | `synthetic_pv_benchmark` | `SYNTHETIC_PROXY` | `SYNTHETIC_SCENARIO_ONLY_NOT_FIELD_VALIDATED` | Synthetic thermal benchmark only; NOT field-validated RUL. |
| `POWER_TRANSFORMER` | `transformer_etth2` | `MEASURED_PUBLIC` | `NOT_TESTABLE` | ETTh2 contains oil temperature and 6 loads ONLY — zero failure/EOL labels, zero DGA/moisture, and zero unit-specific IEC heat-run params. Surrogate horizon-distance labels (Liu 2026 Eq. 11) are rejected. |
| `BESS` | `bess_nasa_22964185` | `MEASURED_PUBLIC` | `EXPERIMENTALLY_VALIDATED_ON_PUBLIC_NASA_CELLS` | MAE=28.78 cycles, RMSE=54.48 cycles, Bias=17.09 cycles, 90% PI Cov=0.333 |

## BESS Forward RUL Forecast Rows (@ SOH_EOL = 70.0% / 1.40 Ah)
| Cell ID | Prefix | Obs Cycle | True EOL Cycle | True RUL | Pred PF RUL | Error (cyc) | 90% PI [lo, hi] | Covered | Status |
|---|---|---:|---:|---:|---:|---:|---|---|---|
| `B0005` | 0.4 | 50 | 125 | 75.0 | 232.8 | 157.8 | [171.7, 347.0] | False | EVALUATED |
| `B0005` | 0.6 | 75 | 125 | 50.0 | 79.2 | 29.2 | [65.7, 102.3] | False | EVALUATED |
| `B0005` | 0.75 | 93 | 125 | 32.0 | 39.7 | 7.7 | [29.2, 54.8] | True | EVALUATED |
| `B0006` | 0.4 | 43 | 109 | 66.0 | 60.3 | -5.7 | [51.1, 76.7] | True | EVALUATED |
| `B0006` | 0.6 | 65 | 109 | 44.0 | 33.0 | -11.0 | [25.6, 43.8] | False | EVALUATED |
| `B0006` | 0.75 | 81 | 109 | 28.0 | 11.6 | -16.4 | [7.3, 18.3] | False | EVALUATED |
| `B0007` | — | — | None | — | — | — | — | — | `RIGHT_CENSORED_AT_EOL` (min SOH=70.02%) |
| `B0018` | 0.4 | 38 | 97 | 59.0 | 39.5 | -19.5 | [32.9, 51.1] | False | EVALUATED |
| `B0018` | 0.6 | 58 | 97 | 39.0 | 48.8 | 9.8 | [40.2, 65.7] | False | EVALUATED |
| `B0018` | 0.75 | 72 | 97 | 25.0 | 26.9 | 1.9 | [21.9, 36.5] | True | EVALUATED |

### Critical Scientific Observation on Calibration
- On real NASA 18650 cells, early-cycle linear PF slopes yield `33.3%` empirical 90% PI coverage (`MAE = 28.78 cycles`, positive bias `+17.09 cycles`) due to late-life nonlinear fade acceleration & capacity regeneration transients. AEGIS reports this under-coverage candidly rather than post-hoc retuning test coverage.