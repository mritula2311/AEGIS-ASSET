# Power Transformer Validation Report (`transformer_etth2` + IEC 60076-7)

- **Dataset & Provenance:** `ETTh2.csv` (`MEASURED_PUBLIC`, `17,420` hourly rows `2016-07-01` to `2018-06-26`, target `top_oil_temp_c`).
- **Deterministic Engine Verification (`IEC 60076-7:2018`):** `UNIT_AND_SCENARIO_VERIFIED` using Ramirez (2025) Table 1 published parameters (`DeltaTheta_HR=15.1 C, k21=2.32, k22=2.05, tau_0=266.8 min, tau_w=9.75 min`) -> `max_hotspot_c = 49.65 °C`.
- **Insulation RUL Status:** `NOT_TESTABLE` (ETTh2 contains oil temperature and 6 loads ONLY — zero failure/EOL labels, zero DGA/moisture, and zero unit-specific IEC heat-run params. Surrogate horizon-distance labels (Liu 2026 Eq. 11) are rejected.).

## Oil Temperature Robustness Scenarios (`HistGradientBoosting`, °C)
| Scenario | MAE | ΔMAE vs Clean |
|---|---:|---:|
| `CLEAN_BASELINE` | 9.1941 | 0.0 |
| `MISSING_20PCT_IMPUTED` | 9.4927 | 0.2985 |
| `NOISE_25PCT_STD` | 9.2089 | 0.0148 |
| `DRIFT_PLUS_0.5_STD` | 9.5918 | 0.3976 |
| `STUCK_SENSOR_50PCT` | 9.9629 | 0.7688 |
| `TIME_SHIFT_2_STEPS` | 9.1869 | -0.0072 |