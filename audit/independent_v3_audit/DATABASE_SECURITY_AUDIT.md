# 12. Database, Governance & Security Audit (`DATABASE_SECURITY_AUDIT.md`)

**Sources Audited:** `storage/db.py`, `aegis_platform.db`, `app.py`, `ui/pages_intel.py`, `audit_part3_systems_and_negative.py` | **Verdict:** **FAIL (RBAC Deprecation Bypass & Unchecked Pickle Loading)**

## 1. Schema, Integrity & Migration Audit
- **20 SQLite Entities Verified:** Exact table list in `aegis_platform.db` matches all 20 ORM classes in `storage/db.py` (`assets`, `asset_configurations`, `datasets`, `dataset_versions`, `signals`, `measurements`, `data_quality_events`, `models`, `model_versions`, `training_runs`, `evaluation_runs`, `model_executions`, `investigations`, `agent_events`, `tool_executions`, `evidence_records`, `health_assessments`, `approval_records`, `reports`, `audit_log`).
- **Foreign Keys & PRAGMA (`DB-01` — DEFECT):** `audit_part3` confirmed `sqlite_pragma_foreign_keys_enabled = False` (`PRAGMA foreign_keys` is `0` by default in SQLite!). Additionally, `TrainingRun`, `EvaluationRun`, `ModelExecution`, `Investigation` omit FK definitions on `dataset_id`/`model_id`/`asset_id`.
- **SHA-256 Checksums (`DB-02` — PARTIAL):** `register_model` computes and stores SHA-256 checksums (`artifact_checksum`), verified across all `59` models, **but runtime inference (`orchestrator.py:405`, `ui/services.py:206`, `temporal_dl`) NEVER verifies SHA-256 before loading!**

## 2. RBAC & Lifecycle Control Vulnerabilities
- **RBAC Deprecation / Downgrade Bypass (`DB-03` — HIGH / FAIL):** Look at `storage/db.py:529`:
  ```python
  if new_status == "APPROVED" and role not in ("Lead Reviewer", "Platform Administrator"):
      raise PermissionError(...)
  ```
  `audit_part3` (`rbac_allows_viewer_to_deprecate: True`) proved that a read-only **`Viewer`** or `Reliability Engineer` CAN downgrade an `APPROVED` model to `DEPRECATED` or `REGISTERED` without authorization! Similarly, `save_approval` (`db.py:603`) does not enforce RBAC in DB layer (`only in UI pages_intel.py:337`), and UI RBAC relies on a client-side `st.selectbox("RBAC Active Role")` in `Settings` with zero authentication.
- **`EXPERIMENTAL` Lifecycle State Missing (`DB-04` — FAIL):** `db.update_model_lifecycle(..., "EXPERIMENTAL", ...)` raises `ValueError: Unsupported lifecycle state: EXPERIMENTAL`.

## 3. Security Review
- **Hard-coded Secrets / Credentials:** Clean — zero API keys or hardcoded secrets found across `.py` files.
- **SQL Injection:** Clean — all queries use SQLAlchemy ORM parameterized bindings (`_ensure_sqlite_migrations` uses fixed string literals only).
- **Unsafe Deserialization (`DB-05` — CRITICAL):** `joblib.load()` and `torch.load(..., weights_only=False)` deserialize arbitrary pickle streams without pre-load SHA-256 verification or exception handling (`neg_08` crashed `agent_4`).
- **Path & Upload Handling:** `app.py:104` enforces `MAX_UPLOAD_MB = 50.0` via in-memory `io.BytesIO`, preventing disk path traversal on uploads (`safe_id` uses MD5 hash); `assets` / `models.artifact_path` paths loaded from DB assume trusted local DB integrity.
- **Concurrent SQLite Writes:** `neg_13_concurrent_db_writes` succeeded (`6/6` concurrent 4-thread LangGraph investigation commits without `database is locked` errors at low load; high-concurrency production would still require WAL mode `PRAGMA journal_mode=WAL` or PostgreSQL).

## 4. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| SEC-01 | All 20 relational SQLite tables & SHA-256 storage | **PASS** | Read-only baseline & `test_langgraph_supervisor_retry_lifecycle_and_reports` (`20` tables, valid SHA-256 stored). | LOW | Add missing FK declarations on `Investigation`/`ModelExecution` and `PRAGMA journal_mode=WAL`. |
| SEC-02 | SQLite Foreign-Key enforcement (`PRAGMA foreign_keys=ON`) | **FAIL** | `audit_part3` measured `sqlite_pragma_foreign_keys_enabled = False`. | MEDIUM | Attach SQLAlchemy `@event.listens_for(Engine, "connect")` enabling `PRAGMA foreign_keys=ON`. |
| SEC-03 | RBAC enforcement on ALL lifecycle & approval actions | **FAIL** | `storage/db.py:529` only guards `APPROVED`; **`Viewer` can set `DEPRECATED`/`REGISTERED` (`audit_part3`)** and `save_approval` has no DB-layer role check. | **HIGH** | Enforce RBAC in DB layer for ALL `update_model_lifecycle` transitions and `save_approval`; require real auth outside local demo mode. |
| SEC-04 | Safe artifact deserialization + checksum check | **FAIL** | No SHA-256 verify before `joblib.load` / `torch.load(weights_only=False)` (`neg_08` crashed `KeyError: 79`). | **CRITICAL** | Verify SHA-256 against `ModelRecord.artifact_checksum` before loading + catch corrupt-file exceptions cleanly. |
| SEC-05 | Zero hardcoded secrets / SQLi / unrestricted upload limits | **PASS** | Parameterized ORM queries, `50 MB` upload check via `BytesIO`, zero API keys in repo. | LOW | None. |

