# PV Inverter Validation Report (`zenodo_17775544` + `synthetic_pv_benchmark`)

- **Track A Status:** `Experimentally validated` on `67,096` measured public 5-min telemetry rows for AC power prediction; `NOT_TESTABLE` for field IGBT Tj / RUL (`ambient + irradiance + ac_power` only).
- **Track B Status:** `Executed` on `12,000` `SYNTHETIC_PROXY` rows; stratified chronological fault classification fixed (`xgb_fault_classifier macro_recall=0.7597`, `rf_fault_classifier macro_recall=0.7386`), PyTorch DL target scaling fixed (`tcn_dl R2=0.8315`, `transformer_dl R2=0.8387`, `horizon=0`).

## Track A Robustness Scenarios (HistGB on Chronological 20% Test Split, kW)
| Scenario | MAE | ΔMAE vs Clean |
|---|---:|---:|
| `CLEAN_BASELINE` | 0.869 | 0.0 |
| `MISSING_20PCT_IMPUTED` | 1.0333 | 0.1643 |
| `NOISE_25PCT_STD` | 0.8988 | 0.0298 |
| `DRIFT_PLUS_0.5_STD` | 0.9235 | 0.0546 |
| `STUCK_SENSOR_50PCT` | 1.2589 | 0.39 |
| `TIME_SHIFT_2_STEPS` | 0.8597 | -0.0093 |