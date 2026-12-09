# 14. Scalability & Performance Audit (`SCALABILITY_AUDIT.md`)

**Sources Audited:** `tests/scalability_benchmark.py`, `data/manifests/scalability_load_test_report.json`, `audit_part3_systems_and_negative.py` | **Verdict:** **PARTIAL**

## 1. Benchmark Methodology & Independent Reproduction (`audit_part3`)
- **Reported Benchmark Issues:** `tests/scalability_benchmark.py` executes **1 single un-warmed iteration** per size, causing `10,000 rows` `HistGB` cold-start (`1484.51 ms`) vs `50k` (`83.21 ms`) and `100k` (`150.31 ms`). Furthermore, its concurrent LangGraph benchmark tested ONLY **4 models** (`physics_baseline`, `rf_regressor`, `hybrid_residual`, `isolation_forest`) over 400 rows (`1,024 ms` mean across 4 threads = `3.7 inv/s`), NOT all `26` Zenodo models (`382.81 ms` single run).
- **Independent Multi-Repetition Warm Benchmark (3 reps, warmup 500 rows, Windows 11, 16 cores, 31.4 GB RAM):**

| Rows | Simulated Assets | HistGB Mean / Median / p95 (ms) | HistGB Std (ms) | RF Mean / Median (ms) | Peak Traced Mem (MB) |
|---|---|---|---|---|---|
| 10,000 | 5 | **22.22** / 22.06 / 22.58 | 0.29 | **40.63** / 40.66 | 2.87 |
| 50,000 | 20 | **81.31** / 80.36 / 83.76 | 2.03 | **53.60** / 56.20 | 14.28 |
| 100,000 | 50 | **151.44** / 152.65 / 154.42 | 3.20 | **82.51** / 86.53 | 28.59 *(matches 27.33 MB)* |
| 250,000 | 100 | **464.85** / 467.79 / 488.46 | 22.45 | **157.28** / 157.33 | 71.77 |

## 2. Stress, Concurrency & Architecture Scalability Assessment
- **Verified Measured Capacity:** Linear $O(N)$ inference scaling verified up to `250,000` rows (`0.46 s`, `71.8 MB`) for single-node batch tree inference, and `6/6` concurrent 4-thread SQLite investigation writes succeeded (`neg_13`).
- **Architectural Limits (Not Production Cluster Tested):**
  1. **Single-Process Modular Monolith:** Streamlit + local SQLite (`without WAL enabled`) + `MemorySaver` cannot scale horizontally across multiple web replicas.
  2. **UI Full-Dataset Memory:** `apply_registered_inference()` scores all loaded rows synchronously on page load (`st.cache_data` in RAM), which degrades when ingesting millions of multi-plant intervals without chunked pagination.
  3. **Concurrency State Risk:** `self._runtime_context` in `InvestigationOrchestrator` requires one orchestrator object per thread (not safely shareable as a singleton under multi-user async load).
  4. **PostgreSQL & Durable Queue Readiness:** SQLAlchemy ORM is cleanly Postgres-portable (`db_url` arg), **except** missing `SqliteSaver`/Postgres checkpoint persistence and missing DB connection pooling configuration for multi-user API load.

## 3. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| SCL-01 | Reproduction of `100k` inference latency & memory (`~150ms`, `~28 MB`) | **PASS** | Warmed 3-rep mean `HistGB = 151.44 ms`, `RF = 82.51 ms`, `28.59 MB` (`audit_part3`). | LOW | Update `tests/scalability_benchmark.py` with warmup + multi-repetition statistics. |
| SCL-02 | Concurrent LangGraph DB writes without locking at 4 threads | **PASS** | `neg_13` (`6/6` concurrent threads persisted cleanly to isolated SQLite). | LOW | Enable SQLite WAL mode (`PRAGMA journal_mode=WAL`) by default. |
| SCL-03 | Multi-user / horizontal distributed readiness | **PARTIAL** | Single-node `MemorySaver` + Streamlit monolith + mutable `_runtime_context` prevents multi-replica clustering. | MEDIUM | Externalize runtime state by `thread_id`, use `PostgresSaver` / `SqliteSaver`, and separate worker queue for heavy investigations. |

