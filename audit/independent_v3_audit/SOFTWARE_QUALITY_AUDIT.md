# 15. Software Quality & Negative Testing Audit (`SOFTWARE_QUALITY_AUDIT.md`)

**Sources Audited:** `tests/test_aegis_platform.py`, `AUDIT_TEST_RESULTS.txt`, `audit_part3_systems_and_negative.py` | **Verdict:** **PARTIAL**

## 1. Existing Pytest Suite Verification (`AUDIT_TEST_RESULTS.txt`)
- Executed `python -m pytest -v tests/test_aegis_platform.py` cleanly: **`9 passed in 16.84s`**, exit code `0`, `0` skipped.
- **Test Quality Assessment:** Existing tests verify real behaviors (MD5 checksums, June correlation `>0.85`, Rainflow peak counting, blocking when `rth`/`fatigue_curve` missing, Multi-Asset isolation, DL sequence inverter boundary, `AppTest` 14-page + 3-asset render). **Gaps:** No test covered corrupted `.joblib` files, Viewer RBAC downgrade bypass, `DEPRECATED` runtime filtering, DL gap-crossing, fault classifier class stratification, or non-circular B7/B8 logic!

## 2. Independent 15 Negative Failure-Path Tests (`audit_part3` on Isolated Temp DB)

| # | Negative Scenario | Result | Safe Behavior? |
|---|---|---|---|
| 1 | Missing dataset / empty DataFrame | Returned `MODEL_NOT_APPLICABLE` | **PASS** |
| 2 | Corrupted CSV columns (`foo`, `bar`) | Canonicalizer produced schema without crash | **PASS** |
| 3 | Invalid non-parseable timestamps | Coerced safely (`all_nat=True`), no crash | **PASS** |
| 4 | Incorrect units (`W` disguised as `kW`, 1000×) | ML ran and flagged `cpdu_gate=55` (`FURTHER_INVESTIGATION_REQUIRED`), did NOT reject units pre-ML | **PARTIAL** |
| 5 | Missing critical signal (`irradiance_wm2 = NaN`) | Triggered `INSUFFICIENT_EVIDENCE` cleanly | **PASS** |
| 6 | Unsupported asset type (`UNKNOWN_ASSET`, Transformer, BESS) | Raised `ValueError` / returned `MODEL_NOT_APPLICABLE` | **PASS** |
| 7 | Missing engineering params (`rth_jc`, `fatigue_curve`) | Returned `BLOCKED_MISSING_PARAMETERS` / `BLOCKED_MISSING_FATIGUE_CURVE` | **PASS** |
| 8 | Corrupted `.joblib` artifact | **CRASHED with unhandled `KeyError: 79`** | **FAIL (CRITICAL)** |
| 9 | Missing external LLM API keys | Completed offline cleanly (`SUPPORTED_WITH_LIMITATIONS`) | **PASS** |
| 10 | Checkpoint across fresh `InvestigationOrchestrator` instance | State lost on restart (`fresh_instance_state_exists: False`) | **FAIL (HIGH)** |
| 11 | Shared orchestrator instance 2-thread run | Completed on small 200-row slice, yet `self._runtime_context` remains structurally non-threadsafe | **PARTIAL** |
| 12 | Invalid report investigation ID | Raised clear `ValueError("Investigation NONEXISTENT-INV not found.")` | **PASS** |
| 13 | Concurrent 4-thread DB writes | `6/6` concurrent writes succeeded cleanly | **PASS** |
| 14 | Unauthorized `Viewer` lifecycle deprecation (`DEPRECATED`) | **`Viewer` succeeded in deprecating a model!** | **FAIL (HIGH)** |
| 15 | LangChain `@tool` schema invocation | All 3 `@tool`s returned valid schemas cleanly | **PASS** |

## 3. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| QA-01 | Existing pytest suite passes reproducibly (`9 passed`) | **PASS** | `AUDIT_TEST_RESULTS.txt`: `9 passed in 16.84s`. | LOW | None. |
| QA-02 | Resilience against corrupt artifacts, unit errors & restart checkpoints | **FAIL** | `neg_08` crashed on bad pickle; `neg_10` loses checkpoints; `neg_04` lacks unit bounds check. | **CRITICAL** | Add SHA-256 verification + `try/except` around artifact loading, add negative test coverage into pytest, and adopt persistent checkpointing. |

