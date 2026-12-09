"""Phase 10: Context-Normalised Persistent Degradation Update (CPDU) Evidence Gate.

CPDU is strictly an EVIDENCE GATE — NOT a physical damage law.
Only when ALL mandatory checks pass may persistent degradation state D_t update:
    D_{t+1} = D_t + G_t * DeltaD_t
where G_t = 1 iff:
    1. Context-conditioned robust residual |z_t| > z_thresh (using MAD / rolling robust scale)
    2. Persistence fraction P_t >= p_min over trailing window
    3. Sensor reliability score Q_t >= q_min
    4. Operating-regime comparability verified (in-domain irradiance / load / temp window)
    5. Model applicability verified (selected baseline model applicable == True)
    6. Evidence sufficiency passed (no critical blocking anomaly/drift disqualification)
Transient spikes, cloud passage, uncalibrated regimes, or degraded sensors hold G_t = 0.
"""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd


CPDU_VERSION = "2.0.0"


def evaluate_cpdu_evidence_gate(
    y_true: np.ndarray,
    y_expected_context: np.ndarray,
    quality_series: np.ndarray,
    regime_comparable_mask: np.ndarray | None = None,
    model_applicable: bool = True,
    evidence_sufficient: bool = True,
    window: int = 12,
    z_thresh: float = 2.5,
    p_min: float = 0.50,
    q_min: float = 0.70,
    alpha_update: float = 0.05,
) -> dict[str, Any]:
    """Evaluate 6-condition CPDU gate G_t and compute gated state trajectory D_t."""
    yt = np.asarray(y_true, dtype=float)
    ye = np.asarray(y_expected_context, dtype=float)
    qt = np.asarray(quality_series, dtype=float)
    n = len(yt)
    if n == 0 or len(ye) != n or len(qt) != n:
        return {
            "status": "CPDU_INSUFFICIENT_DATA",
            "gate_open_any": False,
            "gate_open_count": 0,
            "state_d_final": 0.0,
            "blocked_reasons": ["Empty or misaligned input series for CPDU evaluation."],
        }

    reg_ok = np.ones(n, dtype=bool) if regime_comparable_mask is None else np.asarray(regime_comparable_mask, dtype=bool)
    res = yt - ye
    # Robust rolling MAD scale + global MAD floor (resists transient outliers)
    s_res = pd.Series(res)
    roll_med = s_res.rolling(max(window * 2, 12), min_periods=4).median().bfill().fillna(0.0)
    abs_dev = (s_res - roll_med).abs()
    mad_roll = 1.4826 * abs_dev.rolling(max(window * 2, 12), min_periods=4).median()
    global_mad = max(0.5, float(1.4826 * np.nanmedian(np.abs(res - np.nanmedian(res)))))
    scale = np.maximum(mad_roll.fillna(global_mad).to_numpy(dtype=float), max(0.5, 0.25 * global_mad))

    z = res / scale
    exceed = (np.abs(z) > float(z_thresh)).astype(float)
    persistence_p = pd.Series(exceed).rolling(window, min_periods=1).mean().to_numpy(dtype=float)

    cond_residual = np.abs(z) > float(z_thresh)
    cond_persist = persistence_p >= float(p_min)
    cond_quality = qt >= float(q_min)
    cond_regime = reg_ok
    cond_app = np.full(n, bool(model_applicable), dtype=bool)
    cond_ev = np.full(n, bool(evidence_sufficient), dtype=bool)

    gate = cond_residual & cond_persist & cond_quality & cond_regime & cond_app & cond_ev

    # Persistent degradation state update D_{t+1} = D_t + G_t * alpha * normalized_shift
    d_state = np.zeros(n, dtype=float)
    cur_d = 0.0
    for i in range(n):
        if gate[i]:
            delta_d = float(alpha_update) * min(3.0, abs(float(z[i])) / max(float(z_thresh), 1.0))
            cur_d = min(1.0, cur_d + delta_d)
        d_state[i] = cur_d

    blocked_reasons: list[str] = []
    if not model_applicable:
        blocked_reasons.append("Gate blocked: selected baseline model is not applicable to asset/signals.")
    if not evidence_sufficient:
        blocked_reasons.append("Gate blocked: evidence sufficiency threshold not satisfied.")
    if float(np.mean(cond_quality)) < 0.5:
        blocked_reasons.append(f"Gate suppressed on low sensor quality frames (Q_t < {q_min:.2f}).")
    if float(np.mean(cond_regime)) < 0.5:
        blocked_reasons.append("Gate suppressed outside comparable operating regime window.")

    return {
        "cpdu_version": CPDU_VERSION,
        "status": "CPDU_STATE_UPDATED" if np.any(gate) else "CPDU_GATE_HELD_CLOSED",
        "gate_criteria": {
            "z_thresh": z_thresh,
            "p_min": p_min,
            "q_min": q_min,
            "window": window,
            "model_applicable": bool(model_applicable),
            "evidence_sufficient": bool(evidence_sufficient),
        },
        "mean_abs_residual": round(float(np.nanmean(np.abs(res))), 4),
        "max_abs_z": round(float(np.nanmax(np.abs(z))), 4),
        "max_persistence_p": round(float(np.nanmax(persistence_p)), 4),
        "mean_quality_q": round(float(np.nanmean(qt)), 4),
        "regime_comparable_pct": round(100.0 * float(np.mean(cond_regime)), 2),
        "gate_open_count": int(np.sum(gate)),
        "gate_open_any": bool(np.any(gate)),
        "state_d_final": round(float(d_state[-1]), 4),
        "blocked_reasons": blocked_reasons,
    }

