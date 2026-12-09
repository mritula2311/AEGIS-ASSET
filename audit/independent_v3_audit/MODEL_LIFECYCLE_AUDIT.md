# 16. Model Lifecycle & Operational Readiness Audit (`MODEL_LIFECYCLE_AUDIT.md`)

**Sources Audited:** `storage/db.py`, `agents/orchestrator.py`, `ui/services.py`, `ui/pages_intel.py`, `audit_part3` | **Verdict:** **FAIL (Lifecycle Enforcement Missing at Runtime)**

## 1. Lifecycle Control Audit Findings

| Requirement | Actual Code Behavior | Status | Finding |
|---|---|---|---|
| **Supports `REGISTERED`, `EXPERIMENTAL`, `APPROVED`, `DEPRECATED`** | `db.py:527` accepts only `("REGISTERED", "APPROVED", "DEPRECATED")`. **`EXPERIMENTAL` raises `ValueError`.** | **FAIL** | Missing `EXPERIMENTAL` stage (`experimental_lifecycle_supported: False`). |
| **Prevents unprivileged lifecycle changes** | `db.py:529` ONLY blocks `new_status == "APPROVED"` for non-Lead/Admin roles. **`Viewer` can set `DEPRECATED`/`REGISTERED`!** | **FAIL** | RBAC downgrade vulnerability (`rbac_allows_viewer_to_deprecate: True`). |
| **Prevents silent promotion without validation** | Anyone selecting `Lead Reviewer` in client-side `Settings` can promote ANY model to `APPROVED` without checking metric thresholds or checksums. | **PARTIAL** | Add validation checklist (metric gate + checksum check) prior to `APPROVED`. |
| **Prevents `DEPRECATED` models from running by default** | **`agent_4` (`orchestrator.py:385`) and `apply_registered_inference` (`ui/services.py:198`) load ALL models regardless of `approval_status == "DEPRECATED"`!** | **FAIL** | Verified via `audit_part3`: `deprecated_model_executed_by_agent4: True`! |
| **Model versions immutable & rollback supported** | `register_model` overwrites `ModelRecord` row in place (`id = f"{dataset_id}__{slug}"`) without distinct version ID suffix; `ModelVersion` keeps transition history, though artifacts on disk (`*.joblib`) are overwritten in place on retrain! | **PARTIAL** | Include timestamp/version tag in artifact filename so old approved binaries aren't overwritten by retraining. |
| **Artifact SHA-256 checksums stored & verified at inference** | Checksum IS computed and stored (`artifact_checksum`), **but NEVER verified prior to `joblib.load()` / `torch.load()`**. | **FAIL** | Add mandatory pre-load SHA-256 verification. |
| **Inference uses offline artifacts (no accidental retraining)** | `ui/services.py` & `agents/orchestrator.py` strictly run offline `.joblib` inference — zero hidden retraining occurs. | **PASS** | None. |

## 2. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| LC-01 | Full 4-state lifecycle (`REGISTERED`/`EXPERIMENTAL`/`APPROVED`/`DEPRECATED`) | **FAIL** | `EXPERIMENTAL` rejected at `storage/db.py:527`. | MEDIUM | Add `EXPERIMENTAL` to allowed lifecycle tuple & UI dropdown. |
| LC-02 | Strict runtime blocking of `DEPRECATED` models & pre-load checksum verify | **FAIL** | `audit_part3` proved `agent_4` runs `DEPRECATED` models and crashes on corrupted pickles without SHA-256 verify. | **CRITICAL** | Skip `DEPRECATED` models in `agent_4` & `apply_registered_inference`; require SHA-256 match before `joblib.load()`. |
| LC-03 | Immutable artifact versioning without overwriting approved binaries | **PARTIAL** | `train_models.py` overwrites `dataset__slug.joblib` in place rather than versioned paths. | MEDIUM | Store versioned paths (`dataset__slug__v3.0.0.joblib`) alongside `ModelVersion`. |

