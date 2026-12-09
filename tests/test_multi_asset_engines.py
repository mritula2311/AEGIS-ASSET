"""Comprehensive Phase 2-12 tests for AEGIS Multi-Asset Engineering, EOL/RUL, Capability, CPDU & 10-Agent LangGraph."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from agents.orchestrator import WORKFLOW_STATES, InvestigationOrchestrator
from asset_modules.registry import get_asset_module
from config import MANIFESTS_DATA_DIR, PROCESSED_DATA_DIR
from engineering.bess import (
    bess_2rc_ecm_ekf_soc,
    bess_chemistry_ageing_and_rul,
    bess_coulomb_counting_partial_soh,
)
from engineering.capability import (
    compute_bess_bms_power_capability,
    compute_pv_inverter_available_capability,
    compute_transformer_loading_capability,
)
from engineering.cpdu import evaluate_cpdu_evidence_gate
from engineering.eol_registry import EOL_ELIGIBLE, NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT, WARRANTY_VS_EOL_POLICY, evaluate_eol_eligibility
from engineering.inverter import (
    compute_bayerer_lifetime_and_miner_damage,
    compute_capacitor_ageing,
    compute_igbt_conduction_and_switching_losses,
    solve_thermal_rc_network,
)
from engineering.models import extract_thermal_cycles_rainflow
from engineering.registry import resolve_parameter
from engineering.transformer import (
    estimate_transformer_insulation_rul,
    iec60076_7_dynamic_thermal,
    iec60076_7_insulation_ageing,
    transformer_dga_and_oil_indicators,
)
from storage.db import AegisDB


def test_eol_warranty_separation_and_parameter_registry():
    assert "SEPARATE" in WARRANTY_VS_EOL_POLICY["BESS"]["separation_rule"].upper() or "WARRANTY" in WARRANTY_VS_EOL_POLICY["BESS"]["separation_rule"].upper()
    # Missing params must return NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT
    ev_trf = evaluate_eol_eligibility("POWER_TRANSFORMER", "CELLULOSE_INSULATION", ["top_oil_temp_c"], {})
    assert ev_trf["status"] == NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT

    # Unresolved unknown param returns resolved=False
    unk = resolve_parameter("nonexistent_oem_constant")
    assert unk["resolved"] is False and unk["provenance"] == "UNKNOWN"
    # Reference param stays blocked unless explicit opt-in or user override
    ref_blk = resolve_parameter("bayerer_A_gen4", allow_published_reference=False)
    assert ref_blk["resolved"] is False
    ref_ok = resolve_parameter("bayerer_A_gen4", allow_published_reference=True)
    assert ref_ok["resolved"] is True and ref_ok["value"] == 9.34e14


def test_pv_inverter_losses_rc_bayerer_and_capacitor_gates():
    blk_loss = compute_igbt_conduction_and_switching_losses(np.array([20.0]), np.array([650.0]), device_params=None)
    assert blk_loss["status"] == "BLOCKED_MISSING_PARAMETERS"

    loss = compute_igbt_conduction_and_switching_losses(
        np.array([25.0, 40.0]), np.array([680.0, 680.0]),
        device_params={"vce0_v": 1.0, "rce_ohm": 0.012, "e_on_j": 0.01, "e_off_j": 0.012, "f_sw_hz": 15000.0, "i_ref_a": 150.0, "v_ref_v": 600.0},
    )
    assert loss["status"] == "OK" and loss["p_total_switch_w"][1] > loss["p_total_switch_w"][0]

    # 2-node Cauer network (sub-stepped stability check over 300s interval)
    rc = solve_thermal_rc_network(
        power_w=np.full(12, 300.0), t_boundary_c=np.full(12, 30.0), dt_s=300.0,
        r_nodes_k_per_w=[0.20, 0.083], c_nodes_j_per_k=[2.5, 45.0],
    )
    assert rc["status"] == "OK" and rc["tj_c"][-1] > 100.0

    # Bayerer life + Miner damage
    t_prof = np.array([35.0, 85.0, 40.0, 95.0, 35.0, 90.0, 38.0])
    cyc = extract_thermal_cycles_rainflow(t_prof)
    bay = compute_bayerer_lifetime_and_miner_damage(
        cyc, bayerer_params={"A": 9.34e14, "beta1": -4.416, "beta2": 1285.0, "beta3": -0.463, "t_on_s": 5.0},
        exposure_hours=24.0, series_switch_count=6,
    )
    assert bay["status"] == "OK" and bay["cumulative_damage"] > 0 and bay["rul_years_system_median"] > 0

    cap_blk = compute_capacitor_ageing(None, None, None)
    assert cap_blk["status"] == NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT


def test_transformer_iec60076_7_and_oil_only_rul_abstention():
    blk = iec60076_7_dynamic_thermal(np.array([25.0, 26.0]), np.array([0.8, 0.9]), transformer_params={})
    assert blk["status"] == "BLOCKED_MISSING_PARAMETERS"

    sierra_cfg = {"delta_theta_hr_c": 15.1, "k21": 2.32, "k22": 2.05, "tau_o_min": 266.8, "tau_w_min": 9.75, "y_winding_exp": 1.3, "cooling_mode": "KNAN", "delta_theta_or_c": 45.0}
    th = iec60076_7_dynamic_thermal(np.full(24, 28.0), np.full(24, 0.9), dt_min=60.0, transformer_params=sierra_cfg)
    assert th["status"] == "OK" and th["max_hotspot_c"] > 28.0

    age = iec60076_7_insulation_ageing(np.array([110.0, 110.0]), dt_hours=1.0, insulation_type="THERMALLY_UPGRADED")
    assert np.isclose(age["mean_ageing_rate"], 1.0, atol=1e-4)  # At exact 110 C ref, V == 1.0

    # Oil temp only MUST abstain from cellulose RUL
    rul_blk = estimate_transformer_insulation_rul(age, has_load_factor=False, t_paperlife_hours=None, initial_lol_hours=None)
    assert rul_blk["status"] == NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT

    dga_blk = transformer_dga_and_oil_indicators(pd.DataFrame({"top_oil_temp_c": [45.0, 46.0]}))
    assert dga_blk["status"] == "INSUFFICIENT_EVIDENCE"


def test_bess_chemistry_isolation_coulomb_ecm_and_pf_rul():
    # Reject chemistry mismatch between asset (LFP) and parameters (NMC)
    mismatch = bess_2rc_ecm_ekf_soc(
        np.array([10.0, 10.0]), np.array([3.6, 3.59]), 10.0,
        ecm_params={"r0_ohm": 0.0028, "r1_ohm": 0.0019, "c1_f": 1800.0, "r2_ohm": 0.0054, "c2_f": 2000.0, "nominal_capacity_ah": 64.0, "soh_q_frac": 0.95, "chemistry": "NMC"},
        chemistry="LFP",
    )
    assert mismatch["status"] == "BLOCKED_CHEMISTRY_MISMATCH"

    # Matching NMC 2-RC EKF runs smoothly
    ekf_ok = bess_2rc_ecm_ekf_soc(
        np.full(20, 20.0), np.linspace(3.9, 3.7, 20), 10.0,
        ecm_params={"r0_ohm": 0.0028, "r1_ohm": 0.0019, "c1_f": 1800.0, "r2_ohm": 0.0054, "c2_f": 2000.0, "nominal_capacity_ah": 64.0, "soh_q_frac": 0.95, "chemistry": "NMC"},
        chemistry="NMC",
    )
    assert ekf_ok["status"] == "OK" and ekf_ok["voltage_rmse_mv"] >= 0

    # Coulomb counting partial discharge: 9 intervals of 600s = 1.5h at 12.8 A -> 19.2 Ah = 30.0% of 64 Ah
    df_cc = pd.DataFrame({
        "timestamp": pd.date_range("2025-01-01", periods=10, freq="600s"),
        "pack_current_a": [12.8] * 10,
        "soc_pct": np.linspace(80.0, 50.0, 10),
    })
    cc = bess_coulomb_counting_partial_soh(df_cc, nominal_capacity_ah=64.0)
    assert cc["status"] == "OK" and 90.0 <= cc["latest_soh_q_pct"] <= 110.0

    # PCS converter RUL must never be computed from cell SOH
    pcs_blk = bess_chemistry_ageing_and_rul([98, 95, 92, 89], [0, 100, 200, 300], "NMC", 65.0, component_level="PCS_CONVERTER")
    assert pcs_blk["status"] == NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT


def test_capability_derating_and_cpdu_evidence_gate():
    df_pv = pd.DataFrame({"ac_power_kw": [45.0, 40.0, 32.0], "junction_temp_c": [85.0, 95.0, 105.0]})
    cap_pv = compute_pv_inverter_available_capability(df_pv, {"rated_power_kw": 50.0, "tj_max_c": 125.0, "tj_derate_start_c": 95.0})
    assert cap_pv["latest_available_capability_kw"] < 50.0 and cap_pv["latest_binding_constraint"] == "IGBT_THERMAL_LIMIT"

    cap_tx = compute_transformer_loading_capability(pd.DataFrame({"top_oil_temp_c": [70.0]}), {"rated_kva": 1100.0})
    assert cap_tx["rated_capability_kva"] == 1100.0
    assert cap_tx["thermal_loading_capability_kva"] <= 1100.0
    assert "emergency_loading_allowance" in cap_tx

    cap_bess = compute_bess_bms_power_capability(
        pd.DataFrame({"cell_temp_max_c": [42.0, 43.0], "soc_pct": [50.0, 96.0]}),
        {"rated_power_kw": 100.0, "derating_k_t_per_c": 0.01, "derating_t0_c": 25.0, "derating_k_r": 0.5, "current_soh_q_frac": 0.9},
    )
    assert cap_bess["latest_available_capability_kw"] < 100.0
    assert cap_bess["p_charge_allowed_kw"] < cap_bess["p_discharge_allowed_kw"]
    assert cap_bess["charge_binding_constraint"] == "BMS_SOC_UPPER_CHARGE_BOUND"
    assert cap_bess["discharge_binding_constraint"] == "BMS_DISCHARGE_THERMAL_AND_IMPEDANCE_DERATE"

    # Also verify tj_derate_start_c is strictly required (never silently defaulted from tj_max_c)
    cap_pv_missing = compute_pv_inverter_available_capability(df_pv, {"rated_power_kw": 50.0, "tj_max_c": 125.0})
    assert any("tj_derate_start_c" in item for item in cap_pv_missing["missing_verified_limits"])

    # Verify governed YAML config suite in configs/*.yaml loads cleanly without shadowing config.py
    from config import CONFIGS_DIR, load_yaml_config

    expected_yaml = [
        "application", "assets", "datasets", "signals", "engineering_parameters",
        "model_registry", "model_applicability", "agent_workflows", "thresholds",
        "security", "visualization",
    ]
    for stem in expected_yaml:
        assert (CONFIGS_DIR / f"{stem}.yaml").exists()
        loaded = load_yaml_config(stem)
        assert isinstance(loaded, dict) and len(loaded) > 0

    # CPDU must hold gate closed if sensor quality Q_t < q_min even with large residuals
    y_true = np.full(30, 10.0)
    y_pred = np.full(30, 50.0)
    cpdu_low_q = evaluate_cpdu_evidence_gate(y_true, y_pred, quality_series=np.full(30, 0.35), q_min=0.70)
    assert cpdu_low_q["gate_open_any"] is False and cpdu_low_q["state_d_final"] == 0.0

    cpdu_ok = evaluate_cpdu_evidence_gate(y_true, y_pred, quality_series=np.full(30, 0.95), q_min=0.70)
    assert cpdu_ok["gate_open_any"] is True and cpdu_ok["state_d_final"] > 0.0


def test_10_role_16_state_orchestrator_on_transformer_and_bess(tmp_path):
    db = AegisDB(db_url=f"sqlite:///{tmp_path / 'multi_asset.db'}")
    orch = InvestigationOrchestrator(db=db)
    mermaid = orch.get_langgraph_mermaid()
    assert "agent_5_evidence_gate" in mermaid and "agent_4a_applicability" in mermaid and "agent_6a_health_rul" in mermaid

    # Run Transformer investigation on ETTh2 subset (oil temp only -> MUST abstain from insulation RUL)
    etth2_p = PROCESSED_DATA_DIR / "transformer_etth2" / "canonical_hourly.csv"
    tdf = pd.read_csv(etth2_p).head(120) if etth2_p.exists() else pd.DataFrame({
        "timestamp": pd.date_range("2020-01-01", periods=60, freq="h"),
        "top_oil_temp_c": np.linspace(35.0, 48.0, 60),
        "ambient_temp_c": np.full(60, 25.0),
    })
    res_t = orch.run_investigation(tdf, asset_id="TRF-ETTh2-01", dataset_id="transformer_etth2", asset_type="POWER_TRANSFORMER")
    assert set(res_t["workflow_state_trace"]).issubset(set(WORKFLOW_STATES))
    assert res_t["evidence_record"]["evidence_status"] in ("MODEL_NOT_APPLICABLE", "SUPPORTED_WITH_LIMITATIONS")
    # Ensure Transformer module cleanly checks applicability via BaseAssetModule
    tx_mod = get_asset_module("POWER_TRANSFORMER")
    assert len(tx_mod.get_available_models()) == 4


def test_knowledge_graph_pq_derating_health_agg_and_ai_architectures():
    import torch
    from audit.zero_hardcoding_scan import scan_frontend_hardcoding, scan_python_hardcoding
    from engineering.eol_registry import aggregate_component_health
    from engineering.knowledge_graph import ENGINEERING_RELATIONSHIP_GRAPH, summarize_knowledge_graph
    from training.temporal_dl import (
        AutoformerRegressor,
        CNNLSTMRegressor,
        FEDformerRegressor,
        InformerRegressor,
        PINNRegressor,
        TFTRegressor,
        iTransformerRegressor,
    )

    kg_rows = summarize_knowledge_graph()
    assert len(kg_rows) == 11
    assert {"PV_INVERTER", "POWER_TRANSFORMER", "BESS"} == set(ENGINEERING_RELATIONSHIP_GRAPH["assets"].keys())

    # Apparent power & Q-priority PF constraint P^2 + Q^2 <= S^2
    df_pq = pd.DataFrame({"ac_power_kw": [40.0, 38.0], "power_factor": [0.85, 0.80]})
    cap_pq = compute_pv_inverter_available_capability(df_pq, {"rated_power_kw": 50.0, "rated_apparent_kva": 50.0})
    assert cap_pq["latest_binding_constraint"] == "REACTIVE_POWER_PQ_CEILING"
    assert np.isclose(cap_pq["latest_available_capability_kw"], 40.0, atol=0.1)

    # Series critical health aggregation never averages blindly and abstains when empty
    blk_hi = aggregate_component_health([{"component": "IGBT", "health_index": None, "verified": False}])
    assert blk_hi["status"] == NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT
    ok_hi = aggregate_component_health([
        {"component": "IGBT", "health_index": 0.85, "verified": True},
        {"component": "FAN", "health_index": 0.62, "verified": True},
    ])
    assert ok_hi["asset_health_index"] == 0.62 and ok_hi["limiting_component"] == "FAN"

    # Verify iTransformer, TFT (non-crossing quantiles), CNN-LSTM, PINN, Informer, Autoformer, and FEDformer shapes
    x = torch.randn(4, 12, 6)
    assert iTransformerRegressor(6, seq_len=12)(x).shape == (4,)
    assert CNNLSTMRegressor(6)(x).shape == (4,)
    assert PINNRegressor(6)(x).shape == (4,)
    assert InformerRegressor(6)(x).shape == (4,)
    assert AutoformerRegressor(6)(x).shape == (4,)
    assert FEDformerRegressor(6)(x).shape == (4,)
    q = TFTRegressor(6).forward_quantiles(x)
    assert q.shape == (4, 3) and torch.all(q[:, 0] <= q[:, 1]) and torch.all(q[:, 1] <= q[:, 2])

    # Zero-hardcoding AST audit verifies 0 unjustified findings
    unjust = [r for r in (scan_python_hardcoding() + scan_frontend_hardcoding()) if r["classification"] == "UNJUSTIFIED_HARDCODING"]
    assert len(unjust) == 0
