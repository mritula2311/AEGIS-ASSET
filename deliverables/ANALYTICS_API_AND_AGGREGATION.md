# Analytics Hub API & Multi-Resolution Aggregation Specification

## Endpoint: `GET /api/v1/v4/analytics-hub`
Implemented in `backend/app/api/v1_router.py` -> `backend/app/services/v4_service.py::get_analytics_hub` -> `engineering/analytics_engine.py::compute_analytics_hub_bundle`.

### Query Parameters
- `dataset_id`: `zenodo_17775544` (default) | `synthetic_pv_benchmark` | other registered datasets.
- `asset_id`: optional single inverter (`INV-1`, `INV-2`, `INV-3`) or omitted / `"All Assets"` for fleet aggregation.
- `date_start`, `date_end`: optional ISO date window filters.
- `resolution`: `"hourly"` | `"daily"` (default) | `"weekly"` | `"monthly"`.
- `parameter`: target signal for universal statistical band, boxplot & dispersion series (`ac_power_kw` default).
- `heatmap_metric`: matrix signal (`ac_power_kw`, `derating_pct`, `irradiance_wm2`, `ambient_temp_c`, `efficiency_pct`, `junction_temp_c`).
- `corr_method`: `"pearson"` (default) | `"spearman"`.

### Key Guarantees
1. **Zero Silent Interpolation:** Missing/NaN observations are dropped prior to bucket statistics and reported in `metadata.missing_observations` and `summary.missing_count`.
2. **Fleet vs Single-Asset Integrity:** When `asset_id` is omitted or `"All Assets"`, fleet-wide multi-inverter rankings and heatmaps include all assets; when scoped to one inverter, all tables, scatter plots, heatmaps, and anomaly detectors filter cleanly to that asset.
3. **Cache Isolation:** Responses are keyed by `(dataset_id, asset_id, date_start, date_end, resolution, parameter, heatmap_metric, corr_method)` via `TTLCache`.
4. **Strict Track Separation:** Measured datasets report `"provenance": "MEASURED"` and `supported: False` for missing DC/thermal metrics; synthetic proxy datasets report `"provenance": "SIMULATED"`.

