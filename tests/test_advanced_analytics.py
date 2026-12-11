"""Unit and dataset-integrity tests for engineering/analytics_engine.py."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from engineering.analytics_engine import (
    compute_analytics_hub_bundle,
    compute_elapsed_time_trend,
    compute_electrical_analytics,
    compute_expanded_efficiency_analytics,
    compute_expanded_thermal_analytics,
    compute_heatmaps,
    compute_horizontal_rankings,
    compute_summary_distribution,
    compute_time_resolution_stats,
    detect_persistent_anomalies,
)


def _make_synthetic_frame(n_hours: int = 120, include_thermal_dc: bool = True) -> pd.DataFrame:
    ts = pd.date_range("2025-01-01T00:00:00Z", periods=n_hours, freq="1h")
    rows = []
    for inv_idx, inv in enumerate(["INV-1", "INV-2"]):
        t_h = np.arange(n_hours, dtype=float)
        diurnal = np.maximum(0.0, np.sin((t_h % 24) / 24.0 * np.pi))
        irr = 800.0 * diurnal + 20.0
        amb = 25.0 + 5.0 * diurnal
        p_ac = np.maximum(0.5, 45.0 * diurnal - 0.05 * t_h * (inv_idx + 1))
        for i in range(n_hours):
            row = {
                "timestamp": ts[i],
                "inverter_id": inv,
                "irradiance_wm2": float(irr[i]),
                "ambient_temp_c": float(amb[i]),
                "ac_power_kw": float(p_ac[i]),
            }
            if include_thermal_dc:
                p_dc = float(p_ac[i] / 0.97)
                tj = float(amb[i] + 0.55 * p_ac[i] + 5.0)
                th = float(amb[i] + 0.30 * p_ac[i] + 2.0)
                row.update({
                    "dc_power_kw": p_dc,
                    "dc_voltage_v": 650.0,
                    "dc_current_a": p_dc * 1000.0 / 650.0,
                    "power_factor": 0.99,
                    "junction_temp_c": tj,
                    "heatsink_temp_c": th,
                    "data_origin": "SYNTHETIC_PROXY",
                })
            rows.append(row)
    return pd.DataFrame(rows)


def test_time_resolution_aggregations_no_silent_interpolation() -> None:
    df = _make_synthetic_frame(n_hours=24 * 14, include_thermal_dc=False)
    # Remove an entire day cleanly -> verify NaN exclusion, zero silent interpolation
    df.loc[df["timestamp"].dt.day == 5, "ac_power_kw"] = np.nan

    for res in ["hourly", "daily", "weekly", "monthly"]:
        out = compute_time_resolution_stats(df, "ac_power_kw", resolution=res)
        assert out["supported"] is True
        assert out["resolution"] == res
        assert out["metadata"]["missing_observations"] == 48  # 2 inverters * 24 hours
        assert "Never silently interpolated" in out["metadata"]["missing_value_treatment"]
        assert len(out["buckets"]) >= 1
        assert len(out["boxplots"]) >= 1
        first_box = out["boxplots"][0]["box"]
        assert len(first_box) == 5
        assert first_box[0] <= first_box[1] <= first_box[2] <= first_box[3] <= first_box[4]


def test_elapsed_time_ols_slope_and_low_sample_warning() -> None:
    ts = pd.date_range("2025-01-01T00:00:00Z", periods=48, freq="1h")
    # Exact linear ramp of +2.0 units per day (2.0 / 24 per hour)
    y = pd.Series(10.0 + (np.arange(48) / 24.0) * 2.0)
    res_full = compute_elapsed_time_trend(ts, y, param_name="ambient_temp_c", min_samples=24)
    assert res_full["supported"] is True
    assert res_full["slope_per_day"] == pytest.approx(2.0, abs=1e-4)
    assert res_full["slope_per_hour"] == pytest.approx(2.0 / 24.0, abs=1e-4)
    assert res_full["slope_unit"] == "°C/day"
    assert res_full["trend_direction"] == "INCREASING"
    assert res_full["warning"] is None

    # Low sample warning when n < 24
    res_short = compute_elapsed_time_trend(ts[:10], y[:10], param_name="ambient_temp_c", min_samples=24)
    assert res_short["supported"] is True
    assert res_short["trend_direction"] == "LOW_SAMPLE_WARNING"
    assert res_short["warning"] is not None


def test_summary_distribution_iqr_and_mad() -> None:
    s = pd.Series([10.0, 12.0, 14.0, 16.0, 18.0, 100.0, np.nan])
    d = compute_summary_distribution(s, "ac_power_kw")
    assert d["supported"] is True
    assert d["valid_count"] == 6
    assert d["missing_count"] == 1
    assert d["median"] == pytest.approx(15.0)
    assert d["iqr"] == pytest.approx(d["q3"] - d["q1"])
    assert d["mad"] > 0
    assert d["iqr_outlier_count"] >= 1


def test_electrical_apparent_power_and_missing_withholding() -> None:
    # Public measured without PF / DC -> reactive, apparent, PF scatters must be unsupported
    df_pub = _make_synthetic_frame(n_hours=48, include_thermal_dc=False)
    elec_pub = compute_electrical_analytics(df_pub, resolution="daily")
    assert elec_pub["active_power"]["supported"] is True
    assert elec_pub["reactive_power"]["supported"] is False
    assert elec_pub["apparent_power"]["supported"] is False
    assert elec_pub["power_factor"]["supported"] is False
    assert elec_pub["scatters"]["ac_vs_irradiance"]["supported"] is True
    assert elec_pub["scatters"]["ac_vs_dc_voltage"]["supported"] is False

    # Synthetic/DC+PF frame -> S = sqrt(P^2 + Q^2) and PF = P / S identity holds
    df_syn = _make_synthetic_frame(n_hours=48, include_thermal_dc=True)
    elec_syn = compute_electrical_analytics(df_syn, resolution="daily")
    assert elec_syn["apparent_power"]["supported"] is True
    assert elec_syn["reactive_power"]["supported"] is True
    p_mean = elec_syn["active_power"]["summary"]["mean"]
    q_mean = elec_syn["reactive_power"]["summary"]["mean"]
    s_mean = elec_syn["apparent_power"]["summary"]["mean"]
    assert s_mean == pytest.approx(np.hypot(p_mean, q_mean), rel=0.05)


def test_thermal_and_efficiency_strict_withholding_vs_simulated_tag() -> None:
    df_pub = _make_synthetic_frame(n_hours=48, include_thermal_dc=False)
    th_pub = compute_expanded_thermal_analytics(df_pub, is_synthetic=False)
    eff_pub = compute_expanded_efficiency_analytics(df_pub, is_synthetic=False)
    assert th_pub["thermal_supported"] is False
    assert th_pub["scatters"]["ac_vs_tj"]["supported"] is False
    assert th_pub["scatters"]["ac_vs_delta_t_igbt"]["supported"] is False
    assert eff_pub["supported"] is False

    df_syn = _make_synthetic_frame(n_hours=48, include_thermal_dc=True)
    th_syn = compute_expanded_thermal_analytics(df_syn, cfg={"tj_max_c": 115.0}, is_synthetic=True)
    eff_syn = compute_expanded_efficiency_analytics(df_syn, is_synthetic=True)
    assert th_syn["thermal_supported"] is True
    assert th_syn["provenance"] == "SIMULATED"
    assert th_syn["series_stats"]["delta_t_igbt_c"]["supported"] is True
    assert th_syn["series_stats"]["delta_t_jc_c"]["supported"] is True
    assert th_syn["series_stats"]["delta_t_ha_c"]["supported"] is True
    assert eff_syn["supported"] is True
    assert eff_syn["provenance"] == "SIMULATED"
    assert eff_syn["resolution_stats"]["summary"]["mean"] == pytest.approx(97.0, abs=0.5)


def test_heatmaps_and_unit_grouped_rankings() -> None:
    df_syn = _make_synthetic_frame(n_hours=72, include_thermal_dc=True)
    rankings = compute_horizontal_rankings(df_syn, dataset_id="synthetic_pv_benchmark", dq_events_count=2, is_synthetic=True)
    assert len(rankings["severity_ranking"]) == 2
    assert "formula" in rankings["severity_methodology"]
    assert rankings["severity_methodology"]["provenance"] == "SIMULATED"
    # Verify unit isolation in slope rankings
    for unit_key, rows in rankings["trend_slopes_by_unit"].items():
        for r in rows:
            assert r["slope_unit"] == unit_key

    hm_p = compute_heatmaps(df_syn, resolution="daily", corr_method="pearson", severity_rows=rankings["severity_ranking"])
    hm_s = compute_heatmaps(df_syn, resolution="daily", corr_method="spearman", severity_rows=rankings["severity_ranking"])
    assert hm_p["correlation"]["method"] == "pearson"
    assert hm_s["correlation"]["method"] == "spearman"
    assert len(hm_p["inverter_time"]["cells"]) > 0
    assert len(hm_p["date_hour"]["cells"]) > 0
    assert len(hm_p["severity_matrix"]["cells"]) > 0


def test_eight_class_persistent_anomaly_taxonomy() -> None:
    ts = pd.date_range("2025-02-01T00:00:00Z", periods=120, freq="5min")
    base = np.full(120, 40.0) + np.sin(np.arange(120) / 5.0) * 0.5
    # 1. Single point outlier
    base[10] = 95.0
    # 2. Short duration anomaly (2 pts)
    base[25:27] = 95.0
    # 3. Persistent abnormal condition (8 pts)
    base[40:48] = 98.0
    # 4. Flatline sensor fault (15 identical values)
    base[60:75] = 40.0
    # 5. Sudden regime step shift at end (for CUSUM/EWMA)
    base[90:] = 65.0

    derating = np.full(120, 1.0)
    # Possible degradation pattern on derating (>15% for >=6 pts)
    derating[50:60] = 35.0

    df = pd.DataFrame({
        "timestamp": ts,
        "inverter_id": "INV-1",
        "irradiance_wm2": np.full(120, 750.0),
        "ambient_temp_c": np.full(120, 28.0),
        "ac_power_kw": base,
        "derating_pct": derating,
    })
    out = detect_persistent_anomalies(df, dataset_id="synthetic_pv_benchmark", is_synthetic=True)
    classes = set(out["taxonomy_counts"].keys())
    assert "SINGLE_POINT_OUTLIER" in classes
    assert "SHORT_DURATION_ANOMALY" in classes or "REPEATED_ANOMALY" in classes
    assert "PERSISTENT_ABNORMAL_CONDITION" in classes
    assert "POSSIBLE_DEGRADATION_PATTERN" in classes
    assert "SENSOR_FAULT_OR_DQ_ISSUE" in classes
    assert "SUDDEN_REGIME_CHANGE" in classes or "GRADUAL_TREND_CHANGE" in classes

    hub = compute_analytics_hub_bundle(df, dataset_id="synthetic_pv_benchmark", is_synthetic=True)
    assert "summary_statistics_table" in hub
    assert "persistent_anomalies" in hub


def test_sorted_slope_over_avg_efficiency_and_four_driver_effects() -> None:
    df_syn = _make_synthetic_frame(n_hours=96, include_thermal_dc=True)
    # Supply explicit aperture configuration & temperature-dependent efficiency / PF variation
    # (consistent with real physical measurements where Q and efficiency vary with thermal load)
    t_idx = np.arange(len(df_syn), dtype=float)
    df_syn["rack_area_m2"] = 320.0
    df_syn["power_factor"] = 0.985 + 0.008 * np.cos(t_idx * 0.25)
    eta_phys = np.clip(0.978 - 0.0007 * np.maximum(0.0, df_syn["junction_temp_c"] - 35.0), 0.88, 0.985)
    df_syn["dc_power_kw"] = df_syn["ac_power_kw"] / eta_phys

    rankings = compute_horizontal_rankings(
        df_syn,
        dataset_id="synthetic_pv_benchmark",
        cfg={"rack_area_m2": 320.0, "tj_max_c": 115.0},
        dq_events_count=1,
        is_synthetic=True,
    )

    norm_rows = rankings["normalized_slope_ratio_ranking"]
    assert len(norm_rows) > 0
    for row in norm_rows:
        assert row["avg_efficiency_pct"] is not None
        assert row["slope_over_avg_eff"] == pytest.approx(row["slope"] / row["avg_efficiency_pct"], abs=1e-5)

    # Verify descending absolute magnitude sort order
    mags = [abs(r["slope_over_avg_eff"]) for r in norm_rows]
    assert mags == sorted(mags, reverse=True)

    # Verify all 4 requested physical drivers are analyzed cleanly across all targets
    for tgt in ("derating_pct", "efficiency_pct", "power_loss_kw"):
        eff_drv = rankings["driver_effects"]["by_target"][tgt]
        driver_names = [e["driver"] for e in eff_drv]
        assert set(["ac_power_kw", "reactive_power_kvar", "ambient_temp_c", "junction_temp_c"]) == set(driver_names)
        assert all(e["supported"] is True for e in eff_drv)

    # Verify strict withholding when Q / Tj / eff absent
    df_pub = _make_synthetic_frame(n_hours=96, include_thermal_dc=False)
    df_pub["rack_area_m2"] = 320.0
    r_pub = compute_horizontal_rankings(df_pub, dataset_id="zenodo_17775544", cfg={"rack_area_m2": 320.0}, is_synthetic=False)
    assert all(r["slope_over_avg_eff"] is None for r in r_pub["normalized_slope_ratio_ranking"])
    pub_drv = {e["driver"]: e for e in r_pub["driver_effects"]["by_target"]["derating_pct"]}
    assert pub_drv["ac_power_kw"]["supported"] is True
    assert pub_drv["ambient_temp_c"]["supported"] is True
    assert pub_drv["reactive_power_kvar"]["supported"] is False
    assert pub_drv["junction_temp_c"]["supported"] is False


def test_all_eight_heatmaps_and_no_missing_zero_fill() -> None:
    df_syn = _make_synthetic_frame(n_hours=24 * 7, include_thermal_dc=True)
    df_syn["rack_area_m2"] = 320.0
    hub_syn = compute_analytics_hub_bundle(df_syn, dataset_id="synthetic_pv_benchmark", cfg={"rack_area_m2": 320.0}, resolution="daily", is_synthetic=True)
    hm = hub_syn["heatmaps"]
    for key in [
        "inv_hour_derating",
        "inv_weekday_efficiency",
        "inv_hour_temp",
        "inv_anomaly_occurrence",
        "inv_persistent_anomaly",
        "correlation",
        "missing_data_dq",
        "inverter_time",
        "date_hour",
        "severity_matrix",
    ]:
        assert key in hm
    assert hm["inv_hour_derating"]["supported"] is True
    assert hm["inv_weekday_efficiency"]["supported"] is True
    assert hm["inv_hour_temp"]["signal"] == "junction_temp_c"

    # Without DC power, efficiency heatmap must be honestly UNAVAILABLE (no silent substitution)
    df_pub = _make_synthetic_frame(n_hours=24 * 7, include_thermal_dc=False)
    df_pub["rack_area_m2"] = 320.0
    hub_pub = compute_analytics_hub_bundle(df_pub, dataset_id="zenodo_17775544", cfg={"rack_area_m2": 320.0}, resolution="daily", is_synthetic=False)
    assert hub_pub["heatmaps"]["inv_weekday_efficiency"]["supported"] is False
    assert hub_pub["heatmaps"]["inv_weekday_efficiency"]["provenance"] == "UNAVAILABLE"


def test_shap_explainability_counterfactuals_and_langgraph_agent5b() -> None:
    from fastapi.testclient import TestClient
    from agents.orchestrator import InvestigationOrchestrator, WORKFLOW_STATES
    from backend.app.main import app
    from engineering.shap_engine import NON_CAUSALITY_NOTICE

    assert "SHAP_EXPLANATION_AND_DIAGNOSTICS" in WORKFLOW_STATES
    orch = InvestigationOrchestrator()
    mermaid = orch.get_langgraph_mermaid()
    assert "agent_5b_shap_investigation" in mermaid

    client = TestClient(app)
    fi = client.get("/api/v1/v4/fleet-intelligence?dataset_id=zenodo_17775544").json()
    assert len(fi["fleet_kpis"]) == 15
    assert len(fi["comparison_table"]) >= 3
    row0 = fi["comparison_table"][0]
    assert row0["field_provenance"]["conversion_efficiency_pct"] == "UNAVAILABLE"
    assert row0["field_provenance"]["igbt_temp_c"] == "UNAVAILABLE"

    sh = client.get("/api/v1/v4/shap-explainability?dataset_id=zenodo_17775544").json()
    assert sh["supported"] is True
    assert sh["non_causality_notice"] == NON_CAUSALITY_NOTICE
    assert sh["shap"]["explainer_family"] in ("TreeExplainer", "LinearExplainer", "KernelExplainer")
    assert len(sh["shap"]["global_importance"]) >= 3
    assert len(sh["shap"]["local_waterfall"]) >= 3
    assert len(sh["shap"]["dependence"]) == len(sh["shap"]["global_importance"])
    assert len(sh["shap"]["parameter_relationships"]) == len(sh["shap"]["global_importance"])
    assert len(sh["shap"]["demonstrations"]) >= 2
    assert len(sh["counterfactuals"]) >= 1
    assert all("within_engineering_bounds" in cf for cf in sh["counterfactuals"])

    # Verify quantile_gb median quantile head unwraps cleanly in SHAP
    sh_q = client.get("/api/v1/v4/shap-explainability?dataset_id=zenodo_17775544&model_id=zenodo_17775544__quantile_gb").json()
    assert sh_q["supported"] is True
    assert sh_q["shap"]["explainer_family"] == "TreeExplainer"

    # Verify alerts pipeline across public inverters
    alerts_j = client.get("/api/v1/alerts?dataset_id=zenodo_17775544").json()
    assert len(alerts_j.get("alerts", [])) >= 1
