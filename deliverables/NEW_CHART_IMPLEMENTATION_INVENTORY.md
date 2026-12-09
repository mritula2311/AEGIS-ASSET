# New Chart Implementation Inventory (Additive-Only Analytics Expansion)

All new charts are powered deterministically by `engineering/analytics_engine.py`, exposed through `GET /api/v1/v4/analytics-hub`, rendered via the upgraded `<EChart />` component (`CSV` export, `PNG` export, **Full-Screen View Modal**, interactive tooltips, legend toggling, `dataZoom` pan/zoom), and organized into Section 13 tabs alongside the preserved existing charts.

## 1. Executive Overview (`/`) — Preserved Historical Charts Restored Alongside `NOW`-Split Forecast
| Chart Title | Page & Section | Provenance Badge | Missing-Data Behavior |
|---|---|---|---|
| Estimated Power Loss Over Time (Historical) | `/` | `DERIVED` / `SIMULATED` | Shown strictly for comparable intervals |
| Irradiance, Ambient Temperature & Inverter Output Relationship | `/` | `MEASURED` / `SIMULATED` | Excludes missing/night points |
| Derating Severity & Episode Energy Loss Timeline | `/` | `DERIVED` / `SIMULATED` | Driven by `analyze_inverter_derating` episodes |
| Top Contributing Parameters & Statistical Associations | `/` | `DERIVED` | Drops `UNAVAILABLE` signals |

## 2. Performance Analytics (`/performance`) — Tabs 2 to 5
| Tab | Chart Title | Engine Function | Provenance Guard |
|---|---|---|---|
| Tab 2: Electrical | AC Active Power (Hourly/Daily/Weekly/Monthly Mean, Median, IQR & OLS) | `compute_electrical_analytics` | `MEASURED` / `SIMULATED` |
| Tab 2: Electrical | Reactive Power Q (kVAR) | `compute_electrical_analytics` | Withheld when `power_factor` & `reactive_power_kvar` absent (`zenodo_17775544`) |
| Tab 2: Electrical | Apparent Power $S = \sqrt{P^2 + Q^2}$ | `compute_electrical_analytics` | Withheld on measured dataset without PF/Q |
| Tab 2: Electrical | Power Factor $PF = P / S$ | `compute_electrical_analytics` | Withheld on measured dataset without PF/Q |
| Tab 2: Electrical | 9 Operating-Condition Scatters (`AC vs Irr`, `Ambient`, `Q`, `DC_V`, `DC_I`, `Duration`, `ΔT_IGBT`, `PF vs P`, `Q vs PF`) | `_scatter_bundle` | Each scatter individually withheld when required paired inputs are missing |
| Tab 3: Statistics | Selected Parameter Multi-Resolution Band Chart (Mean, Median, Q1–Q3 IQR, Moving Avg, OLS Slope) | `compute_time_resolution_stats` | `StatMetaStrip` shows valid $n$, missing $n$, coverage %, UTC window, no-interpolation notice & low-sample warning |
| Tab 3: Statistics | Parameter Distribution Box Plot `[Min, Q1, Median, Q3, Max]` | `compute_time_resolution_stats` | Dynamic bucket size & resolution switching |
| Tab 3: Statistics | Rolling IQR, Rolling MAD & Bucket Outlier Count Chart | `compute_time_resolution_stats` | Labels IQR/MAD as dispersion bounds (NOT confidence intervals) |
| Tab 4: Rankings | Inverter Provisional Severity Ranking (Horizontal Bar, 0–100) | `compute_horizontal_rankings` | Exposes formula, weights, missing-indicator renormalization & coverage % |
| Tab 4: Rankings | Parameter Impact Ranking (Model Importance vs Statistical Corr vs Missing) | `get_v4_impacting_parameters` | Highlights absent parameters in Slate Grey |
| Tab 4: Rankings | Unit-Grouped Elapsed-Time Trend Slopes (`kW/day`, `%/day`, `°C/day`, `kVAR/day`) | `compute_horizontal_rankings` | Separate bar chart per compatible unit — never mixes `%` and `°C` on one axis |
| Tab 4: Rankings | Operating-Condition Impact (Mean AC Output by Irradiance Bin) | `get_analytics_hub` | Excludes sparse bins ($n < 5$) |
| Tab 5: Heatmaps | Inverter × Time Heatmap | `compute_heatmaps` | Metric & resolution selector controlled |
| Tab 5: Heatmaps | Parameter Correlation Matrix (`Pearson r` or `Spearman ρ`) | `compute_heatmaps` | Paired sample counts displayed below; `"Correlation ≠ Causation"` note |
| Tab 5: Heatmaps | Date × Hour-of-Day Operating Heatmap | `compute_heatmaps` | Real UTC hour-of-day stratification |
| Tab 5: Heatmaps | Inverter × Provisional Severity Indicator Matrix | `compute_heatmaps` | Leaves missing cells blank rather than zero-filling |

## 3. Thermal Intelligence (`/thermal`) — Tabs 2 & 3
| Tab / Section | Chart Title | Engine Function | Provenance Guard |
|---|---|---|---|
| Tab 2: Relationships | 6 Thermal Scatters (`P vs Tj`, `P vs ΔT_IGBT`, `Tj vs Tair`, `Th vs Tj`, `Headroom vs P`, `Q vs ΔT_IGBT`) | `compute_expanded_thermal_analytics` | Completely withheld on `zenodo_17775544`; marked `SIMULATED` on `synthetic_pv_benchmark` |
| Tab 3: Trends | Multi-Resolution Bands & Boxplots (`Tj`, `ΔT_IGBT`, `Headroom`, `ΔT_jc`, `ΔT_ha`) | `compute_expanded_thermal_analytics` | Shows measured Ambient Temp boundary stats on public track while IGBT $T_j$ remains withheld |

## 4. Conversion Efficiency (`/efficiency`) — Tab 2
| Chart Title | Engine Function | Provenance Guard |
|---|---|---|
| Daily & Weekly Efficiency Mean, Median, IQR & OLS Slope | `compute_expanded_efficiency_analytics` | Strictly requires `dc_power_kw > 1.0 kW` & `ac_power_kw` |
| Daily & Weekly Efficiency Box Plots | `compute_expanded_efficiency_analytics` | Explicit disclaimer: statistical slope ≠ permanent irreversible degradation |
| Efficiency vs Active Power, Reactive Power, Ambient Temp & ΔT_IGBT Scatters | `compute_expanded_efficiency_analytics` | Each scatter withheld individually when channels missing |

## 5. Fault & Anomaly Analysis (`/fault-analysis`) — Section 9 Panel
| Chart / View | Engine Function | Provenance Guard |
|---|---|---|
| 8-Class Persistent Anomaly & Drift Event Frequency Bar Chart | `detect_persistent_anomalies` | `SIMULATED` badge on synthetic benchmark, `DERIVED` on public dataset |
| Interactive Class-Filterable 8-Class Event Investigation Table | `detect_persistent_anomalies` | Captures start, end, duration, baseline, max deviation, persistence & investigation requirement |

