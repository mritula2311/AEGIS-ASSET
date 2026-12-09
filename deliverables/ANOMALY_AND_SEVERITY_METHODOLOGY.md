# Anomaly Detection Taxonomy & Provisional Severity Methodology

## 1. Eight-Class Persistent Change & Anomaly Detection (`detect_persistent_anomalies`)
All classes record asset ID, signal, detection method, UTC start/end timestamps, duration in minutes, affected observations, robust median baseline, peak deviation magnitude, severity, persistence status, evidence reference, confidence, and `requires_investigation`.

| Class ID | Trigger Logic | Typical Persistence | Investigation Gate |
|---|---|---|---|
| `SINGLE_POINT_OUTLIER` | Run length $L = 1$ with $z^{\text{MAD}} > 3.5$ | Transient (1 step) | `False` (Log only) |
| `SHORT_DURATION_ANOMALY` | Run length $2 \le L \le 3$, $< 3$ repeated runs | Short burst | `False` unless repeated |
| `REPEATED_ANOMALY` | Run length $2 \le L \le 3$ and $\ge 3$ separate runs across window | Intermittent recurring | `True` |
| `PERSISTENT_ABNORMAL_CONDITION` | Contiguous run $L \ge 4$ exceeding $z^{\text{MAD}} > 3.5$ | Persistent | `True` |
| `SUDDEN_REGIME_CHANGE` | Two-sided CUSUM exceedance (`cusum_h = 5.0`, `cusum_k = 0.5`) on median-centered residuals | Sustained step shift | `True` |
| `GRADUAL_TREND_CHANGE` | EWMA drift exceedance (`ewma_alpha = 0.2`) over median-centered residuals | Slow sustained drift | `True` |
| `POSSIBLE_DEGRADATION_PATTERN` | Derating run $L \ge 6$ steps with mean daytime derating $> 15\%$ | Sustained output loss | `True` |
| `SENSOR_FAULT_OR_DQ_ISSUE` | Rolling window zero-variance flatline (`std <= 1e-6`) while active (`|x| > 0.05`) | Sensor stuck / flatline | `True` |

## 2. Provisional Inverter Severity Screening Score (`compute_horizontal_rankings`)
Status: **`PROVISIONAL_SCREENING_SCORE (Not Calibrated Physics-of-Failure)`**, version `v1.0.0`.
Base indicator weights:
- Mean Daytime Derating % (`derating_norm`): `0.30`
- Efficiency Drop vs Non-Derated Baseline (`efficiency_drop_norm`): `0.20`
- Robust MAD Anomaly Frequency (`anomaly_norm`): `0.20`
- Dataset Data-Quality Deficit (`dq_deficit_norm`): `0.15`
- Peak Junction Thermal Excursion Above 75°C (`thermal_norm`): `0.15`

**Strict Missing-Input Rule:** Unavailable indicators (e.g., `efficiency_drop_norm` and `thermal_norm` on `zenodo_17775544`) are NEVER substituted with `0`. Weights are renormalized solely across available indicators:
$$\text{Score} = \sum_{i \in \text{available}} \left(\frac{w_i}{\sum_{j \in \text{available}} w_j}\right) \cdot \text{norm}_i$$
Both `weight_coverage_pct` and `missing_indicators` are exposed in the API and UI table.

