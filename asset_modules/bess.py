"""Independent Battery Energy Storage System (BESS) asset module implementing BaseAssetModule.

Maintains strict BESS domain isolation:
- Chemistry-specific SOH_Q, SOH_R, 2-RC ECM/EKF SOC, and calendar/cycle ageing.
- Separates electrochemical Cell/Module/Pack/System ageing from PCS converter reliability.
- Distinguishes engineering SOH_EOL cutoffs from manufacturer commercial warranty rules.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from asset_modules.base import BaseAssetModule
from config import EVIDENCE_STATUSES
from engineering.bess import (
    bess_2rc_ecm_ekf_soc,
    bess_chemistry_ageing_and_rul,
    bess_coulomb_counting_partial_soh,
    bess_resistance_health_and_imbalance,
)
from engineering.capability import compute_bess_bms_power_capability
from engineering.eol_registry import NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT, evaluate_eol_eligibility


BESS_CAPABILITY_REGISTRY: list[dict[str, Any]] = [
    {
        "model_family": "bess_coulomb_soh",
        "display_name": "Partial-Discharge Coulomb-Counting SOH_Q (Ledro 2026)",
        "category": "State of Health",
        "required_signals": ["pack_current_a", "soc_pct"],
        "required_config": ["nominal_capacity_ah", "chemistry"],
        "optional_signals": ["cell_temp_max_c"],
        "assumptions": ["Valid over discharge segments with C-rate <= 0.5 C and dSOC >= 3%"],
        "prohibited_claims": ["Cannot compute SOH_R impedance fade or PCS converter damage"],
    },
    {
        "model_family": "bess_ecm_ekf_soc",
        "display_name": "2-RC Equivalent Circuit Model + EKF SOC (Wang 2026)",
        "category": "State Estimation",
        "required_signals": ["pack_voltage_v", "pack_current_a"],
        "required_config": ["chemistry", "nominal_capacity_ah", "r0_ohm", "r1_ohm", "c1_f", "r2_ohm", "c2_f"],
        "optional_signals": ["cell_temp_max_c"],
        "assumptions": ["Requires chemistry-matched OCV-SOC curve and HPPC RC parameters"],
        "prohibited_claims": ["Never apply NMC 2-RC parameters to LFP or LTO without OCV & HPPC calibration"],
    },
    {
        "model_family": "bess_imbalance_and_resistance",
        "display_name": "Cell Voltage/Thermal Imbalance & DC Resistance Indicator",
        "category": "Pack Diagnostics",
        "required_signals": ["pack_voltage_v", "pack_current_a"],
        "required_config": [],
        "optional_signals": ["cell_voltage_spread_mv", "cell_temp_max_c", "cell_temp_min_c"],
        "assumptions": ["Pack weakest series cell bottlenecks usable energy"],
        "prohibited_claims": ["High imbalance is not standalone RUL without capacity/resistance fade trajectory"],
    },
    {
        "model_family": "bess_bms_capability_derating",
        "display_name": "BMS Thermal, SOC & SOH Power Capability Ceiling (Wang 2026 Eq. 18)",
        "category": "Operating Capability",
        "required_signals": ["cell_temp_max_c", "soc_pct"],
        "required_config": ["rated_power_kw"],
        "optional_signals": ["pack_voltage_v"],
        "assumptions": ["Instantaneous BMS dispatch envelope P_available(t)"],
        "prohibited_claims": ["BMS capability derating is temporary/operational, NOT irreversible SOH loss"],
    },
    {
        "model_family": "bess_pcs_subsystem_reliability",
        "display_name": "Bidirectional PCS Power Semiconductor & Capacitor Subsystem",
        "category": "PCS Converter Subsystem",
        "required_signals": ["pcs_heatsink_temp_c", "pcs_junction_temp_c", "pcs_ac_power_kw"],
        "required_config": ["pcs_igbt_bayerer_params", "pcs_rth_jc_c_per_kw"],
        "optional_signals": [],
        "assumptions": ["Evaluated as an independent converter asset boundary, separate from battery cells"],
        "prohibited_claims": ["Cell capacity SOH never applies to PCS IGBTs/capacitors"],
    },
]


class BESSModule(BaseAssetModule):
    def get_asset_type(self) -> str:
        return "BESS"

    def get_module_status(self) -> str:
        return "DEVELOPMENT_UNCONFIGURED"

    def get_engine_readiness(self) -> str:
        return "ACTIVE_SCENARIO_AND_PHYSICS_READY"

    def get_supported_signals(self) -> list[dict[str, str]]:
        return [
            {"signal": "pack_voltage_v", "unit": "V", "role": "Battery pack / cell terminal voltage"},
            {"signal": "pack_current_a", "unit": "A", "role": "Charge/discharge current (+ = discharge convention)"},
            {"signal": "soc_pct", "unit": "%", "role": "State of Charge"},
            {"signal": "cell_temp_max_c", "unit": "°C", "role": "Maximum monitored cell temperature"},
            {"signal": "cell_temp_min_c", "unit": "°C", "role": "Minimum monitored cell temperature"},
            {"signal": "cell_voltage_spread_mv", "unit": "mV", "role": "Max minus min series cell voltage"},
            {"signal": "cycle_count", "unit": "cycles", "role": "Equivalent full cycles / cycle index"},
            {"signal": "measured_capacity_ah", "unit": "Ah", "role": "Reference capacity measurement (lab / cycling benchmark)"},
        ]

    def get_required_parameters(self) -> list[dict[str, str]]:
        return [
            {"parameter": "chemistry", "unit": "enum", "required_for": "Cell chemistry isolation (NMC/LFP/LCO/etc.)"},
            {"parameter": "nominal_capacity_ah", "unit": "Ah", "required_for": "SOH_Q = Q/Q_nom & Coulomb integration"},
            {"parameter": "rated_power_kw", "unit": "kW", "required_for": "BMS capability derating"},
            {"parameter": "soh_eol_threshold_pct", "unit": "%", "required_for": "Engineering EOL cutoff (separate from warranty)"},
        ]

    def get_available_models(self) -> list[dict[str, Any]]:
        return list(BESS_CAPABILITY_REGISTRY)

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
        for spec in BESS_CAPABILITY_REGISTRY:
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
                reason = "Applicable with chemistry isolation & explicit EOL boundaries."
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
        out: dict[str, Any] = {"asset_type": "BESS", "chemistry": cfg.get("chemistry", "UNSPECIFIED")}

        cc_res = bess_coulomb_counting_partial_soh(df, nominal_capacity_ah=cfg.get("nominal_capacity_ah"))
        out["coulomb_soh"] = {k: v for k, v in cc_res.items() if k != "soh_segments"}

        if {"pack_voltage_v", "pack_current_a"}.issubset(df.columns) and cfg.get("r0_ohm") is not None:
            dt_s = 10.0
            if "timestamp" in df and len(df) >= 2:
                ts = pd.to_datetime(df["timestamp"], errors="coerce").dropna()
                if len(ts) >= 2:
                    dt_s = float(np.clip(ts.diff().dt.total_seconds().fillna(10.0).to_numpy(dtype=float), 0.1, 3600.0).mean())
            ecm_res = bess_2rc_ecm_ekf_soc(
                current_a=df["pack_current_a"].fillna(0.0).values,
                voltage_v=df["pack_voltage_v"].ffill().bfill().values,
                dt_s=dt_s,
                ecm_params={**cfg, "soh_q_frac": (cc_res.get("latest_soh_q_pct") or 100.0) / 100.0},
                chemistry=cfg.get("chemistry"),
            )
            out["ecm_ekf"] = {k: v for k, v in ecm_res.items() if k not in ("soc_est_pct", "v_pred_v")}
        else:
            out["ecm_ekf"] = {"status": "BLOCKED_MISSING_PARAMETERS", "reason": "Missing voltage/current or calibrated 2-RC ECM parameters."}

        out["resistance_and_imbalance"] = bess_resistance_health_and_imbalance(df)
        out["capability_derating"] = compute_bess_bms_power_capability(df, asset_config=cfg)

        # RUL estimation from measured/estimated SOH history if >=4 time-spaced SOH points exist
        soh_pts = cc_res.get("soh_segments", [])
        if "soh_pct" in df and "timestamp" in df and df["soh_pct"].notna().sum() >= 4:
            sub = df[["timestamp", "soh_pct"]].dropna()
            t0 = pd.to_datetime(sub["timestamp"]).iloc[0]
            days = (pd.to_datetime(sub["timestamp"]) - t0).dt.total_seconds().to_numpy(dtype=float) / 86400.0
            out["cell_rul"] = bess_chemistry_ageing_and_rul(
                soh_history_pct=sub["soh_pct"].to_numpy(dtype=float),
                time_days=days,
                chemistry=cfg.get("chemistry"),
                soh_eol_pct=cfg.get("soh_eol_threshold_pct"),
                mean_temp_c=float(df["cell_temp_max_c"].mean()) if "cell_temp_max_c" in df else None,
            )
        elif len(soh_pts) >= 4 and "timestamp" in df:
            ts = pd.to_datetime(df["timestamp"])
            t0 = ts.iloc[0]
            days = np.array([(ts.iloc[s["segment_end_idx"]] - t0).total_seconds() / 86400.0 for s in soh_pts])
            vals = np.array([s["soh_q_pct"] for s in soh_pts])
            out["cell_rul"] = bess_chemistry_ageing_and_rul(
                soh_history_pct=vals,
                time_days=days,
                chemistry=cfg.get("chemistry"),
                soh_eol_pct=cfg.get("soh_eol_threshold_pct"),
            )
        else:
            out["cell_rul"] = {
                "status": NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT,
                "reason": "Insufficient SOH degradation trajectory or missing chemistry / SOH_EOL cutoff.",
            }

        out["pcs_subsystem_status"] = evaluate_eol_eligibility(
            "BESS", "PCS_CONVERTER", available_signals=[c for c in df.columns if df[c].notna().any()], available_params=cfg
        )
        return out

    def run_ml_inference(self, df: pd.DataFrame, dataset_id: str) -> dict[str, Any]:
        return {"asset_type": "BESS", "dataset_id": dataset_id, "rows_scored": int(len(df))}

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
        rul_status = (eng_results.get("cell_rul") or {}).get("status")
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
            "asset_type": "BESS",
            "evidence_status": evidence["evidence_status"],
            "engineering_summary": eng_results,
            "rul_status": (eng_results.get("cell_rul") or {}).get("status", NOT_ESTIMABLE_EVIDENCE_INSUFFICIENT),
        }
