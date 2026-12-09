"""Independent Power Transformer asset module implementing BaseAssetModule.

Maintains strict transformer domain isolation (IEC 60076-7 dynamic thermal &
Arrhenius/Montsinger cellulose insulation ageing + IEEE C57.104 DGA gates).
Never shares PV inverter or BESS equations/assumptions.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from asset_modules.base import BaseAssetModule
from config import EVIDENCE_STATUSES
from engineering.capability import compute_transformer_loading_capability
from engineering.eol_registry import EOL_ELIGIBLE, NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT, evaluate_eol_eligibility
from engineering.transformer import (
    estimate_transformer_insulation_rul,
    iec60076_7_dynamic_thermal,
    iec60076_7_insulation_ageing,
    transformer_dga_and_oil_indicators,
)


TRANSFORMER_CAPABILITY_REGISTRY: list[dict[str, Any]] = [
    {
        "model_family": "iec60076_7_dynamic_thermal",
        "display_name": "IEC 60076-7 Dynamic Top-Oil & Hot-Spot Model",
        "category": "Thermal Engineering",
        "required_signals": ["ambient_temp_c", "load_factor_pu"],
        "required_config": ["delta_theta_hr_c", "k21", "k22", "tau_o_min", "tau_w_min", "y_winding_exp", "cooling_mode"],
        "optional_signals": ["top_oil_temp_c"],
        "assumptions": ["Valid IEC 60076-7 heat-run test parameters matching transformer cooling mode"],
        "prohibited_claims": ["Never apply ONAN exponents to ONAF/OFAF or transfer Sierra Brava 1100 kVA Table 1 parameters unverified"],
    },
    {
        "model_family": "iec60076_7_insulation_ageing",
        "display_name": "IEC 60076-7 Arrhenius / Montsinger Cellulose Ageing",
        "category": "Ageing & Degradation",
        "required_signals": ["ambient_temp_c", "load_factor_pu"],
        "required_config": ["delta_theta_hr_c", "k21", "k22", "tau_o_min", "tau_w_min", "y_winding_exp", "cooling_mode", "insulation_type"],
        "optional_signals": ["top_oil_temp_c", "winding_hotspot_temp_c"],
        "assumptions": ["Uses absolute Kelvin T_H + 273.15; thermally upgraded 110 C vs non-upgraded 98 C reference"],
        "prohibited_claims": ["Cannot compute cellulose insulation RUL from top-oil temperature forecasting alone"],
    },
    {
        "model_family": "transformer_dga_screening",
        "display_name": "Oil Condition & DGA Gas Screening",
        "category": "Dielectric & Oil Health",
        "required_signals": ["top_oil_temp_c", "dga_h2_ppm", "dga_c2h2_ppm"],
        "required_config": ["oil_type"],
        "optional_signals": ["dga_ch4_ppm", "dga_c2h4_ppm", "oil_moisture_ppm"],
        "assumptions": ["Periodic lab or online DGA gas telemetry calibrated in ppm"],
        "prohibited_claims": ["Never infer dissolved gases or moisture from oil temperature alone"],
    },
    {
        "model_family": "transformer_loading_capability",
        "display_name": "Nameplate & Thermal Loading Capability (Derating)",
        "category": "Operating Capability",
        "required_signals": ["top_oil_temp_c"],
        "required_config": ["rated_kva"],
        "optional_signals": ["load_factor_pu"],
        "assumptions": ["Instantaneous kVA limit from verified thermal ceilings"],
        "prohibited_claims": ["Capability derating is not irreversible cellulose DP ageing"],
    },
]


class TransformerModule(BaseAssetModule):
    def get_asset_type(self) -> str:
        return "POWER_TRANSFORMER"

    def get_module_status(self) -> str:
        return "DEVELOPMENT_UNCONFIGURED"

    def get_engine_readiness(self) -> str:
        return "ACTIVE_SCENARIO_AND_PHYSICS_READY"

    def get_supported_signals(self) -> list[dict[str, str]]:
        return [
            {"signal": "load_current_a", "unit": "A", "role": "LV/HV winding load current"},
            {"signal": "load_factor_pu", "unit": "p.u.", "role": "Per-unit transformer load ratio K(t)"},
            {"signal": "top_oil_temp_c", "unit": "°C", "role": "Measured top-oil temperature"},
            {"signal": "winding_hotspot_temp_c", "unit": "°C", "role": "Fiber-optic winding hot-spot temperature (when available)"},
            {"signal": "ambient_temp_c", "unit": "°C", "role": "Ambient air/cooling medium temperature"},
            {"signal": "cooling_stage_state", "unit": "state", "role": "ONAN/ONAF/OFAF cooling stage status"},
            {"signal": "dga_h2_ppm", "unit": "ppm", "role": "Dissolved Hydrogen gas"},
            {"signal": "dga_c2h2_ppm", "unit": "ppm", "role": "Dissolved Acetylene gas"},
            {"signal": "oil_moisture_ppm", "unit": "ppm", "role": "Oil moisture water content"},
        ]

    def get_required_parameters(self) -> list[dict[str, str]]:
        return [
            {"parameter": "rated_kva", "unit": "kVA", "required_for": "Nameplate loading ratio K(t) & capability"},
            {"parameter": "delta_theta_hr_c", "unit": "K", "required_for": "IEC 60076-7 winding hot-spot gradient"},
            {"parameter": "k21", "unit": "dimless", "required_for": "IEC 60076-7 winding transient factor"},
            {"parameter": "k22", "unit": "dimless", "required_for": "IEC 60076-7 oil/winding coupling"},
            {"parameter": "tau_o_min", "unit": "min", "required_for": "Top-oil thermal time constant"},
            {"parameter": "tau_w_min", "unit": "min", "required_for": "Winding thermal time constant"},
            {"parameter": "y_winding_exp", "unit": "dimless", "required_for": "Winding exponent K(t)^y"},
            {"parameter": "cooling_mode", "unit": "enum", "required_for": "IEC cooling class (ONAN/ONAF/KNAN)"},
            {"parameter": "t_paperlife_hours", "unit": "h", "required_for": "Cellulose EOL reference life (e.g. 20-30 yr)"},
        ]

    def get_available_models(self) -> list[dict[str, Any]]:
        return list(TRANSFORMER_CAPABILITY_REGISTRY)

    def check_model_applicability(
        self,
        df: pd.DataFrame,
        asset_config: dict[str, Any] | None = None,
        provenance_map: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        cfg = asset_config or {}
        prov = provenance_map or {}
        avail = {c for c in df.columns if df[c].notna().any()} if not df.empty else set()
        results: list[dict[str, Any]] = []
        for spec in TRANSFORMER_CAPABILITY_REGISTRY:
            miss_s = [s for s in spec["required_signals"] if s not in avail]
            miss_c = [c for c in spec["required_config"] if cfg.get(c) in (None, False, 0)]
            if miss_s or miss_c:
                status = "MODEL_NOT_APPLICABLE"
                app = False
                reason = "; ".join(
                    ([f"Missing signals: {', '.join(miss_s)}"] if miss_s else [])
                    + ([f"Missing config: {', '.join(miss_c)}"] if miss_c else [])
                )
            else:
                syn = any("synthetic" in str(prov.get(s, "")).lower() for s in spec["required_signals"])
                status = "SUPPORTED_WITH_LIMITATIONS" if syn else "SUPPORTED"
                app = True
                reason = "Applicable with verified scenario/reference parameters." if syn else "All required transformer signals & IEC parameters verified."
            results.append(
                {
                    "model_family": spec["model_family"],
                    "display_name": spec["display_name"],
                    "category": spec["category"],
                    "applicable": app,
                    "applicability_status": status,
                    "missing_signals": miss_s,
                    "missing_config": miss_c,
                    "reason": reason,
                    "assumptions": spec["assumptions"],
                    "prohibited_claims": spec["prohibited_claims"],
                }
            )
        return results

    def preprocess_asset_data(self, df: pd.DataFrame) -> pd.DataFrame:
        d = df.copy()
        if "timestamp" in d and d["timestamp"].notna().any():
            d = d.sort_values("timestamp").reset_index(drop=True)
        return d

    def run_engineering_analysis(self, df: pd.DataFrame, asset_config: dict[str, Any] | None = None) -> dict[str, Any]:
        cfg = asset_config or {}
        out: dict[str, Any] = {"asset_type": "POWER_TRANSFORMER"}
        dt_min = float(cfg.get("dt_min", 60.0))
        if "timestamp" in df and len(df) >= 2:
            ts = pd.to_datetime(df["timestamp"], errors="coerce").dropna()
            if len(ts) >= 2:
                med = float(ts.diff().dt.total_seconds().median() or 3600.0) / 60.0
                if med > 0:
                    dt_min = med

        has_load = "load_factor_pu" in df and df["load_factor_pu"].notna().any()
        measured_to = df["top_oil_temp_c"].values if ("top_oil_temp_c" in df and df["top_oil_temp_c"].notna().any()) else None
        hotspot_arr = None

        if has_load and "ambient_temp_c" in df and df["ambient_temp_c"].notna().any():
            therm = iec60076_7_dynamic_thermal(
                ambient_temp_c=df["ambient_temp_c"].ffill().fillna(25.0).values,
                load_factor_pu=df["load_factor_pu"].fillna(0.0).values,
                dt_min=dt_min,
                transformer_params=cfg,
                measured_top_oil_temp_c=measured_to,
            )
            out["iec60076_7_thermal"] = {k: v for k, v in therm.items() if k not in ("top_oil_temp_c", "delta_hotspot_c", "hotspot_temp_c")}
            if therm.get("status") == "OK":
                hotspot_arr = therm["hotspot_temp_c"]
                ageing = iec60076_7_insulation_ageing(
                    hotspot_arr, dt_hours=dt_min / 60.0, insulation_type=str(cfg.get("insulation_type", "THERMALLY_UPGRADED"))
                )
                out["insulation_ageing"] = {k: v for k, v in ageing.items() if k != "relative_ageing_rate"}
                out["insulation_rul"] = estimate_transformer_insulation_rul(
                    ageing_res=ageing,
                    has_load_factor=True,
                    t_paperlife_hours=cfg.get("t_paperlife_hours"),
                    initial_lol_hours=cfg.get("initial_lol_hours"),
                )
            else:
                out["insulation_rul"] = estimate_transformer_insulation_rul(None, has_load_factor=True)
        else:
            out["iec60076_7_thermal"] = {
                "status": "BLOCKED_MISSING_SIGNALS",
                "reason": "Missing ambient_temp_c or load_factor_pu for IEC 60076-7 dynamic hot-spot calculation.",
            }
            out["insulation_rul"] = estimate_transformer_insulation_rul(None, has_load_factor=has_load)

        out["dga_indicators"] = transformer_dga_and_oil_indicators(df, oil_type=cfg.get("oil_type"))
        out["capability_derating"] = compute_transformer_loading_capability(df, asset_config=cfg, hotspot_series_c=hotspot_arr)
        out["eol_eligibility"] = evaluate_eol_eligibility(
            "POWER_TRANSFORMER",
            "CELLULOSE_INSULATION",
            available_signals=[c for c in df.columns if df[c].notna().any()],
            available_params=cfg,
        )
        return out

    def run_ml_inference(self, df: pd.DataFrame, dataset_id: str) -> dict[str, Any]:
        return {
            "asset_type": "POWER_TRANSFORMER",
            "dataset_id": dataset_id,
            "rows_scored": int(len(df)),
            "status": "OIL_TEMP_FORECAST_ONLY_NO_RUL_LABELS" if len(df) > 0 else "EMPTY_DATASET",
        }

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
        rul_status = (eng_results.get("insulation_rul") or {}).get("status")
        if df.empty or not applicable:
            status = "MODEL_NOT_APPLICABLE"
        elif quality_score < 0.7:
            status = "INSUFFICIENT_EVIDENCE"
        elif blocked or rul_status == NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT:
            status = "SUPPORTED_WITH_LIMITATIONS"
        else:
            status = "SUPPORTED"
        assert status in EVIDENCE_STATUSES
        return {
            "evidence_status": status,
            "applicable_count": len(applicable),
            "blocked_count": len(blocked),
            "rul_status": rul_status,
        }

    def generate_health_assessment(
        self,
        asset_id: str,
        evidence: dict[str, Any],
        eng_results: dict[str, Any],
        ml_results: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "asset_id": asset_id,
            "asset_type": "POWER_TRANSFORMER",
            "evidence_status": evidence["evidence_status"],
            "engineering_summary": eng_results,
            "rul_status": (eng_results.get("insulation_rul") or {}).get("status", NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT),
        }
