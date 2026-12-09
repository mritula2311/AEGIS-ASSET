# Parameter-to-Chart Dependency Mapping

## Primary Public Dataset (`zenodo_17775544` — `MEASURED_PUBLIC` / `DERIVED`)
Observed signals: `ac_power_kw`, `irradiance_wm2`, `irradiance_ghi_wm2`, `clearsky_gti_wm2`, `ambient_temp_c`, `relative_humidity_pct`, `wind_speed_ms`, `cloud_cover_pct`, `rack_area_m2` plus derived `expected_ac_kw`, `derating_pct`, `power_loss_kw`.
**Absent channels:** `dc_voltage_v`, `dc_current_a`, `dc_power_kw`, `power_factor`, `reactive_power_kvar`, `heatsink_temp_c`, `junction_temp_c`.

| Parameter | Unit | Provenance on Public Track | Derived / Downstream Charts Enabled | Withheld When Missing |
|---|---|---|---|---|
| `ac_power_kw` | kW | `MEASURED` | Active Power Trend, Boxplots, IQR/MAD Dispersion, Operating Scatters, Severity Ranking, Inverter×Time & Date×Hour Heatmaps, 8-Class Anomalies | Never synthetic |
| `expected_ac_kw`, `derating_pct`, `power_loss_kw` | kW / % | `DERIVED` | Expected vs Actual AC Power, Power Loss Timeline, Derating % Horizon (> NOW), Severity Ranking, Slope Ranking | Excluded on night/low irradiance (`expected < min_expected_kw`) |
| `irradiance_wm2`, `ambient_temp_c` | W/m², °C | `MEASURED` | Irradiance/Ambient/AC Curves, Operating-Condition Impact Bins, Correlation Matrix, Measured Ambient Boundary Boxplot/Trend | Absent points omitted cleanly (`missing_count`) |
| `reactive_power_kvar`, `apparent_power_kva`, `power_factor` | kVAR, kVA, — | `UNKNOWN` (Public) / `SIMULATED` (Benchmark) | Electrical Analytics (Q, S, PF Trends & Scatters) | Explicitly WITHHELD on `zenodo_17775544` |
| `dc_power_kw`, `dc_voltage_v`, `dc_current_a`, `efficiency_pct` | kW, V, A, % | `UNKNOWN` (Public) / `SIMULATED` (Benchmark) | DC-to-AC Conversion Efficiency Daily/Weekly Trends, Boxplots & Scatters | Explicitly WITHHELD on `zenodo_17775544` |
| `junction_temp_c`, `heatsink_temp_c`, `delta_t_igbt_c`, `delta_t_jc_c`, `delta_t_ha_c`, `thermal_headroom_c` | °C | `UNKNOWN` (Public) / `SIMULATED` (Benchmark) | Expanded Thermal Scatters ($P$ vs $T_j$, $P$ vs $\Delta T$), Rainflow Cycles, Thermal IQR/MAD Trends & Boxplots | Explicitly WITHHELD on `zenodo_17775544` |

