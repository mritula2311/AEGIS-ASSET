"""Active PV Inverter asset module implementing the BaseAssetModule contract."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from asset_modules.base import BaseAssetModule
from config import EVIDENCE_STATUSES
from engineering.capability import compute_pv_inverter_available_capability
from engineering.eol_registry import evaluate_eol_eligibility
from engineering.inverter import (
    compute_bayerer_lifetime_and_miner_damage,
    compute_capacitor_ageing,
)
from engineering.models import (
    MODEL_CAPABILITY_REGISTRY,
    check_model_applicability as _pv_check_app,
    compute_efficiency_and_losses,
    compute_igbt_fatigue,
    expected_pv_power_baseline,
    extract_thermal_cycles_rainflow,
    rank_value_of_information,
)


class PVInverterModule(BaseAssetModule):
    def get_asset_type(self) -> str:
        return "PV_INVERTER"

    def get_module_status(self) -> str:
        return "ACTIVE_VALIDATED"

    def get_supported_signals(self) -> list[dict[str, str]]:
        return [
            {"signal": "ac_power_kw", "unit": "kW", "role": "Primary AC active power output"},
            {"signal": "dc_power_kw", "unit": "kW", "role": "DC input power (optional in public datasets)"},
            {"signal": "dc_voltage_v", "unit": "V", "role": "DC bus voltage"},
            {"signal": "dc_current_a", "unit": "A", "role": "DC input current"},
            {"signal": "irradiance_wm2", "unit": "W/m²", "role": "Plane-of-array / global tilted irradiance"},
            {"signal": "ambient_temp_c", "unit": "°C", "role": "Ambient temperature"},
            {"signal": "wind_speed_ms", "unit": "m/s", "role": "External convective wind speed"},
            {"signal": "heatsink_temp_c", "unit": "°C", "role": "Heatsink boundary temperature"},
            {"signal": "junction_temp_c", "unit": "°C", "role": "IGBT junction temperature (or synthetic proxy)"},
        ]

    def get_required_parameters(self) -> list[dict[str, str]]:
        return [
            {"parameter": "rack_area_m2", "unit": "m²", "required_for": "PV array physics baseline"},
            {"parameter": "rth_jc_c_per_kw", "unit": "°C/kW", "required_for": "Calibrated steady/dynamic thermal RC"},
            {"parameter": "fatigue_curve_available", "unit": "bool", "required_for": "Miner IGBT fatigue calculation"},
        ]

    def get_available_models(self) -> list[dict[str, Any]]:
        return list(MODEL_CAPABILITY_REGISTRY)

    def check_model_applicability(
        self,
        df: pd.DataFrame,
        asset_config: dict[str, Any] | None = None,
        provenance_map: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        return _pv_check_app(df, asset_config=asset_config, provenance_map=provenance_map)

    def preprocess_asset_data(self, df: pd.DataFrame) -> pd.DataFrame:
        d = df.copy()
        if "timestamp" in d and d["timestamp"].notna().any():
            d = d.sort_values("timestamp").reset_index(drop=True)
        return d

    def run_engineering_analysis(self, df: pd.DataFrame, asset_config: dict[str, Any] | None = None) -> dict[str, Any]:
        cfg = asset_config or {}
        out: dict[str, Any] = {}
        if {"irradiance_wm2", "ambient_temp_c"}.issubset(df.columns) and cfg.get("rack_area_m2"):
            area = np.full(len(df), float(cfg["rack_area_m2"]))
            p_exp = expected_pv_power_baseline(df["irradiance_wm2"], df["ambient_temp_c"], area)
            out["pv_baseline_mean_kw"] = round(float(np.nanmean(p_exp)), 3)
        if {"dc_power_kw", "ac_power_kw"}.issubset(df.columns):
            eff = compute_efficiency_and_losses(df["dc_power_kw"], df["ac_power_kw"])
            out["mean_efficiency_pct"] = round(float(np.nanmean(eff["efficiency_pct"])), 2)
            out["mean_total_losses_kw"] = round(float(np.nanmean(eff["total_conversion_losses_kw"])), 3)
            out["igbt_loss_boundary_note"] = eff["boundary_note"]
        if "junction_temp_c" in df and df["junction_temp_c"].notna().sum() >= 10:
            cyc = extract_thermal_cycles_rainflow(df["junction_temp_c"].dropna().values)
            fat = compute_igbt_fatigue(cyc, fatigue_curve_params=None)
            out["rainflow_cycles"] = int(len(cyc))
            out["igbt_fatigue_status"] = fat["status"]
            if cfg.get("bayerer_params"):
                exp_h = None
                if "timestamp" in df and len(df) >= 2:
                    ts = pd.to_datetime(df["timestamp"], errors="coerce").dropna()
                    if len(ts) >= 2:
                        exp_h = max(0.1, (ts.max() - ts.min()).total_seconds() / 3600.0)
                out["bayerer_rul"] = compute_bayerer_lifetime_and_miner_damage(
                    cyc, bayerer_params=cfg["bayerer_params"], exposure_hours=exp_h
                )
        out["capability_derating"] = compute_pv_inverter_available_capability(df, asset_config=cfg)
        out["capacitor_ageing"] = compute_capacitor_ageing(
            df["capacitor_core_temp_c"].values if "capacitor_core_temp_c" in df else None,
            df["dc_voltage_v"].values if "dc_voltage_v" in df else None,
            cap_params=cfg.get("capacitor_params"),
        )
        out["eol_eligibility"] = evaluate_eol_eligibility(
            "PV_INVERTER",
            "IGBT_POWER_SEMICONDUCTOR",
            available_signals=[c for c in df.columns if df[c].notna().any()],
            available_params=cfg,
        )
        return out

    def run_ml_inference(self, df: pd.DataFrame, dataset_id: str) -> dict[str, Any]:
        return {"asset_type": "PV_INVERTER", "dataset_id": dataset_id, "rows_scored": int(len(df))}

    def validate_evidence(
        self,
        df: pd.DataFrame,
        eng_results: dict[str, Any],
        ml_results: dict[str, Any],
        applicability: list[dict[str, Any]],
        quality_score: float,
    ) -> dict[str, Any]:
        applicable = [a for a in applicability if a["applicable"]]
        blocked = [a for a in applicability if not a["applicable"]]
        voi = rank_value_of_information(applicability)
        if not applicable or df.empty:
            status = "MODEL_NOT_APPLICABLE"
        elif quality_score < 0.7:
            status = "INSUFFICIENT_EVIDENCE"
        elif blocked:
            status = "SUPPORTED_WITH_LIMITATIONS"
        else:
            status = "SUPPORTED"
        assert status in EVIDENCE_STATUSES
        return {"evidence_status": status, "applicable_count": len(applicable), "blocked_count": len(blocked), "voi": voi}

    def generate_health_assessment(
        self,
        asset_id: str,
        evidence: dict[str, Any],
        eng_results: dict[str, Any],
        ml_results: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "asset_id": asset_id,
            "asset_type": "PV_INVERTER",
            "evidence_status": evidence["evidence_status"],
            "engineering_summary": eng_results,
            "voi": evidence.get("voi", []),
        }

