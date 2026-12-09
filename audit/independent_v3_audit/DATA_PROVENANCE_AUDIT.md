# 3. Dataset Integrity, Timestamp & Provenance Audit (`DATA_PROVENANCE_AUDIT.md`)

**Audit Script:** `audit_part1_env_and_data.py`, `audit_part1_timestamps.py` | **Overall Category Verdict:** **PASS (with Critical Timestamp Precision Note)**

## 1. Zenodo 17775544 Primary Dataset Reproduction
- **Raw Inventory (`data/raw/17775544/`):** Independently verified **7/7** CSV files (3 inverter CSVs: `316,044 + 78,212 + 65,086 = 459,342` 15-s rows; 4 weather CSVs: Solcast PT5M + Open-Meteo hourly). All 7 MD5 hashes matched `md5_expected` verbatim (`md5_match: true`).
- **Canonical Dataset (`data/processed/zenodo_17775544/canonical_telemetry.csv`):**
  - **Rows:** `67,096` (reproduces `67,096` claim). **Columns:** `21`.
  - **Inverter Counts:** `INV-2: 22,468`, `INV-1: 22,404`, `INV-3: 22,224`.
  - **Time Window (UTC):** `2023-11-03 00:00:00+00:00` to `2024-06-25 23:50:00+00:00` across 3 intermittent campaigns (`Nov–Feb`, `Apr–May`, `Jun`).
  - **Sampling Step & Duplicates:** Median step `300.0 s` across all 3 assets; `0` duplicate `(inverter_id, timestamp)` pairs; `0` negative `ac_power_kw` values.
  - **Weather Coverage:** `99.097%` non-null irradiance/ambient (`66,490` `MEASURED_PUBLIC`, `606` (`0.9032%`) `UNKNOWN_PROVENANCE`); `clearsky_gti_wm2` missingness `17.3602%` (absent during Open-Meteo-only window after `2024-06-05`).

## 2. Critical Timestamp & `+4.0h` Open-Meteo Alignment Investigation
- **Original Formats:**
  - Solcast (`weather_data_01.06.2023-30.06.2023.csv`, `01.10.2023-05.06.2024.csv`): ISO-8601 with explicit fixed `+02:00` offset year-round (`no DST toggle`). Converted to UTC, Solcast solar noon is **`09:25 – 10:00 UTC`** (~32°E longitude).
  - Inverter telemetry (`inverters_*.csv`): Naive strings (e.g., `2023-11-03 00:00:45`). Converted to UTC (`utc=True`), `inverter1` peaks at **`08:50 – 09:47 UTC`** (`corr(inv1, Solcast GTI) = 0.9253` across `18,515` overlapping 5-min rows), confirming raw inverter timestamps are UTC-aligned within ~20–35 min (consistent with SE-tilted azimuth `~-12°` / interval centering).
  - Open-Meteo (`weather_data_01.06.2023-01.06.2024.csv`, `01.06.2024-26.06.2024.csv`): Naive hourly strings (`2023-06-01T00:00`), consistently peaking at **`13:00` naive clock** in EVERY month (Jan–Dec; **no DST jump**).
- **Quantitative Sweep (`audit_part1_timestamps.py` & `audit_part1_env_and_data.py`):**
  - Open-Meteo vs Solcast UTC across all overlap (`N=80,064`): `r(0h)=0.5058`, **`r(-3h)=0.9359`**, `r(-4h)=0.9013`. Monthly continuous median peak delta (`OM - Solcast UTC`) spans `+2.88h` (Jan) to `+3.50h` (Nov) — overall **`~+3.25h`**.
  - Open-Meteo vs Inverter1 in the **June 2024 Open-Meteo-only gap (`2024-06-07..25`, `N=3,538`)**: `r(0h)=0.1516` → `r(-3h)=0.9050` → **`r(-4h)=0.9566`** (`GHI: 0.9517`) → `r(-5h)=0.8759`.
- **Audit Conclusion on `+4.0h` Shift:** The `-4.0h` subtraction in `data/pipeline.py:270` is quantitatively beneficial for June 2024 inverter alignment (`r = 0.9566`) and fully reproducible, **however**: (a) `investigate_open_meteo_utc_offset()` (`pipeline.py:222`) truncates to integer `.hour` (`13 - 9 = +4.0h`) rather than fractional hours (`13.0 - 9.75 = +3.25h`), and (b) Zenodo 17775544 source CSVs lack official coordinate/timezone metadata declaring exact Open-Meteo export timezone or plant azimuth.

## 3. Dataset Inventory, External Isolation & Provenance Separation

| Dataset ID | Asset Type | Source / DOI | Targets Available | Provenance Tag | Suitability |
|---|---|---|---|---|---|
| `zenodo_17775544` | `PV_INVERTER` (`INV-1..3`) | Zenodo `10.5281/zenodo.17775544` | `ac_power_kw` (kW), weather (5-min UTC) | `MEASURED_PUBLIC` (+ `DERIVED_FROM_MEASURED` ramps/specific yield) | Valid for PV power regression & context screening; **NO $T_j$, heatsink, DC power, or fatigue curves**. |
| `zenodo_24791229` | Meteorology only | Zenodo `10.5281/zenodo.24791229` (`Solar_Forecasting_Research_Data.zip`, `20.8 MB`, MD5 verified) | Irradiance (`ALLSKY_SFC_SW_DWN`), `T2M`, `RH2M`, `WS10M` | `MEASURED_PUBLIC` | Regional meteorology reference only; **isolated in `data/external/24791229/`**. Verified **8/8 AEGMO PV inverter models blocked** as `MODEL_NOT_APPLICABLE`. |
| `synthetic_pv_benchmark` | `PV_INVERTER` (`INV-01..05`) | Generated synthetic CSV (`12,000` rows, `36` cols, `2026-11-01..17`) | `junction_temp_c`, `heatsink_temp_c`, `dc_power_kw`, `scenario_label` | `SYNTHETIC_PROXY` | Pipeline/thermal-proxy testing ONLY; never valid for real field accuracy claims. |
| `track_c_corruption_benchmark.csv` | Synthetic ablation slice (`300` rows) | `research/ablation_b0_b8.py` | Synthetic faults/drift | `SYNTHETIC_PROXY` | Controlled corruption testing; see AEGMO audit regarding B7/B8 oracle leakage. |

## 4. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| DAT-01 | Zenodo `17775544` MD5 & 7-file inventory verification | **PASS** | `raw_manifest.json` + `audit_part1_env_and_data.py` (`7/7 md5_match=True`). | LOW | None. |
| DAT-02 | Canonical reproduction (`67,096` rows, `99.097%` wx cov) | **PASS** | `canonical_telemetry.csv` exact match (`67,096` rows, `99.097%` weather). | LOW | None. |
| DAT-03 | Timestamp `+4.0h` physical justification | **PARTIAL** | `pipeline.py:222-270` aligns June 2024 to `r=0.9566`, but integer `.hour` rounding masks true `+3.25h` solar-noon delta vs Solcast (`r=0.9359` at `-3h` vs `0.9013` at `-4h`). | MEDIUM | Switch `investigate_open_meteo_utc_offset()` to continuous `hour + minute/60` and test sensitivity (`-3h` vs `-4h`) explicitly. |
| DAT-04 | Zenodo `24791229` isolation & AEGMO rejection | **PASS** | Stored in `data/external/24791229/`; `check_model_applicability(chennai.csv)` returned `MODEL_NOT_APPLICABLE` for all 8 PV models. | LOW | None. |
| DAT-05 | Strict `MEASURED_PUBLIC` vs `SYNTHETIC_PROXY` separation | **PASS** | Track A (`ac_power_kw`) and Track B (`junction_temp_c`) never merged in DB, model cards, UI tabs, or ablation files. | LOW | Add guard in `ui/pages_ops.py:render_asset_fleet` filtering `HealthAssessment` by active dataset ID to prevent cross-dataset asset ID collision on custom uploads. |

