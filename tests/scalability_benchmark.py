"""Measured scalability and load-test benchmark for AEGIS Asset Intelligence (Section 15E)."""
from __future__ import annotations

import json
import tempfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from agents.orchestrator import InvestigationOrchestrator
from config import ARTIFACTS_DIR, MANIFESTS_DATA_DIR, PROCESSED_DATA_DIR
from storage.db import AegisDB, Asset, ModelRecord


def run_scalability_load_test() -> dict[str, Any]:
    zpath = PROCESSED_DATA_DIR / "zenodo_17775544" / "canonical_telemetry.csv"
    base_df = pd.read_csv(zpath, parse_dates=["timestamp"])
    rf_bundle = joblib.load(ARTIFACTS_DIR / "zenodo_17775544" / "zenodo_17775544__rf_regressor.joblib")
    hgb_bundle = joblib.load(ARTIFACTS_DIR / "zenodo_17775544" / "zenodo_17775544__histgb_regressor.joblib")
    feats = hgb_bundle["features"]
    med = pd.Series(hgb_bundle["medians"])

    # 1. Data volume & asset scaling
    volume_results = []
    for target_rows, n_assets in [(10_000, 5), (50_000, 20), (100_000, 50)]:
        reps = int(np.ceil(target_rows / len(base_df)))
        big = pd.concat([base_df] * reps, ignore_index=True).iloc[:target_rows].copy()
        big["inverter_id"] = [f"SCALE-INV-{i % n_assets:02d}" for i in range(len(big))]

        tracemalloc.start()
        t0 = time.perf_counter()
        X = big.reindex(columns=feats).replace([np.inf, -np.inf], np.nan).fillna(med).fillna(0.0)
        _ = hgb_bundle["model"].predict(X)
        hgb_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        t1 = time.perf_counter()
        _ = rf_bundle["model"].predict(X)
        rf_ms = round((time.perf_counter() - t1) * 1000.0, 2)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        volume_results.append(
            {
                "rows": target_rows,
                "simulated_assets": n_assets,
                "histgb_inference_ms": hgb_ms,
                "rf_inference_ms": rf_ms,
                "peak_traced_mb": round(peak_bytes / (1024 * 1024), 2),
            }
        )

    # 2. Concurrent multi-agent LangGraph investigations & SQLite query latency
    with tempfile.TemporaryDirectory() as tmpdir:
        load_db = AegisDB(db_url=f"sqlite:///{Path(tmpdir) / 'load_test.db'}")
        sample_df = base_df[base_df["inverter_id"] == "INV-1"].head(400).copy()
        load_db.register_dataset_and_assets(
            dataset_meta={
                "id": "zenodo_17775544",
                "name": "Load Test Zenodo",
                "source_type": "MEASURED_PUBLIC",
                "doi": "10.5281/zenodo.17775544",
                "license": "cc-by-4.0",
                "retrieved_utc": "2026-12-08T00:00:00Z",
                "raw_checksums_json": "{}",
                "processed_path": str(zpath),
                "manifest_path": None,
                "row_count": len(sample_df),
                "start_timestamp": str(sample_df["timestamp"].min()),
                "end_timestamp": str(sample_df["timestamp"].max()),
                "provenance_summary_json": "{}",
            },
            signals_meta=[],
            quality_events=[],
            assets_meta=[{"id": "INV-1", "name": "INV-1", "rack_area_m2": 107.1}],
        )
        for slug in ["physics_baseline", "rf_regressor", "hybrid_residual", "isolation_forest"]:
            card = json.loads((ARTIFACTS_DIR / "zenodo_17775544" / f"zenodo_17775544__{slug}.card.json").read_text(encoding="utf-8"))
            load_db.register_model(
                {
                    "id": card["id"],
                    "name": card["name"],
                    "version": card["version"],
                    "category": card["category"],
                    "dataset_id": card["dataset_id"],
                    "target_name": card["target_name"],
                    "target_provenance": card["target_provenance"],
                    "features_json": json.dumps(card["features"]),
                    "metrics_json": json.dumps(card["metrics"]),
                    "validation_protocol": card["validation_protocol"],
                    "artifact_path": card["artifact_path"],
                    "limitations": card["limitations"],
                    "trained_at": card["trained_at"],
                }
            )

        def _worker(idx: int) -> float:
            orch = InvestigationOrchestrator(db=load_db)
            t_s = time.perf_counter()
            orch.run_investigation(sample_df, asset_id="INV-1", dataset_id="zenodo_17775544", objective=f"Load test #{idx}")
            return (time.perf_counter() - t_s) * 1000.0

        t_conc = time.perf_counter()
        with ThreadPoolExecutor(max_workers=4) as pool:
            latencies = list(pool.map(_worker, range(8)))
        wall_s = round(time.perf_counter() - t_conc, 3)

        t_q = time.perf_counter()
        _ = load_db.fetch_table(ModelRecord, limit=100)
        _ = load_db.fetch_table(Asset, limit=100)
        _ = load_db.count_rows()
        db_query_ms = round((time.perf_counter() - t_q) * 1000.0, 2)
        load_db.engine.dispose()

    report = {
        "volume_and_asset_scaling": volume_results,
        "concurrent_investigations": {
            "worker_threads": 4,
            "total_investigations": 8,
            "wall_time_s": wall_s,
            "throughput_inv_per_s": round(8.0 / max(wall_s, 1e-3), 2),
            "mean_investigation_latency_ms": round(float(np.mean(latencies)), 2),
            "max_investigation_latency_ms": round(float(np.max(latencies)), 2),
        },
        "sqlite_query_latency_ms": db_query_ms,
    }
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (MANIFESTS_DATA_DIR / "scalability_load_test_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    print(json.dumps(run_scalability_load_test(), indent=2))

