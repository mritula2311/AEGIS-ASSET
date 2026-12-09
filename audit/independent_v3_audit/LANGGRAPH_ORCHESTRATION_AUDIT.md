# 9. LangGraph & LangChain Orchestration Audit (`LANGGRAPH_ORCHESTRATION_AUDIT.md`)

**Sources Audited:** `agents/orchestrator.py`, `audit_part3_systems_and_negative.py` | **Verdict:** **PARTIAL**

## 1. Real LangGraph Architecture Inspection
- **Framework Proof:** Uses `langgraph.graph.StateGraph(InvestigationState)` (`langgraph 1.2.25`), `MemorySaver` checkpointer (`langgraph.checkpoint.memory`), `add_node` (9 nodes: `supervisor_plan`, `agent_1_data_intel`, `agent_2_sensor_reliability`, `agent_3_operating_context`, `agent_4_engineering_aegmo`, `agent_5_evidence_gate`, `supervisor_retry_gate`, `agent_6_reporting`, `supervisor_close`), `add_conditional_edges("agent_5_evidence_gate", _route_after_evidence)`, `builder.compile(checkpointer=self.checkpointer)`, `graph.invoke(..., thread_id=inv_id)`, and `draw_mermaid()`.
- **LangChain Tools:** 3 `@tool` functions from `langchain_core.tools` (`tool_inspect_dataset_schema`, `tool_evaluate_cusum_ewma_drift`, `tool_rank_voi_recommendations`), invoked via `.invoke({...})` and persisted to `tool_executions`.

## 2. Critical Behavioral Findings & Controlled Failure Tests (`audit_part3`)

1. **Corrupted Artifact Unhandled Crash (`CRITICAL` / `FAIL`):** In `neg_08_corrupt_artifact`, writing invalid bytes to `.joblib` caused `agent_4` (`orchestrator.py:405`: `joblib.load(art_path)`) to **crash with unhandled `KeyError: 79`**! There is NO `try/except` around `joblib.load()` and NO SHA-256 checksum verification against `ModelRecord.artifact_checksum` before loading!
2. **Ephemeral In-Memory Checkpointer (`PARTIAL`):** `neg_10_langgraph_checkpoint` proved `MemorySaver` stores checkpoints ONLY in process RAM (`same_instance_state_exists: True`, `fresh_instance_state_exists_after_restart: False`). Application restarts or worker replacement cannot resume interrupted threads.
3. **Deprecated Models Still Executed (`FAIL`):** Marking a model `DEPRECATED` in SQLite did NOT stop `agent_4` (`deprecated_model_executed_by_agent4: True`).
4. **Retry Gate Is Logging-Only (`PARTIAL`):** `supervisor_retry_gate` increments `retries` and emits an escalation event, then unconditionally goes to `agent_6_reporting` (`orchestrator.py:779`). It does not re-attempt recovery, fallback to simpler models, or re-run `Agent 2`/`Agent 4`.
5. **Hybrid Execution Depends on DB Query Ordering (`HIGH`):** `agent_4` (`orchestrator.py:428`) skips `hybrid_residual` silently if `ModelRecord` rows arrive with `hybrid_residual` before `physics_baseline`.
6. **DL `.pt` Artifacts Never Run Live Inference (`PARTIAL`):** `orchestrator.py:397-400` logs `"OFFLINE_EVALUATED_PT_ARTIFACT"` without loading or scoring `.pt` sequences.
7. **Mutable Instance State `self._runtime_context` (`MEDIUM`):** `orchestrator.py:134, 808` stores `df_asset` and `q_series` on `self._runtime_context` outside `InvestigationState`! While tests calling `InvestigationOrchestrator(db=...)` per thread succeeded, sharing one `InvestigationOrchestrator` instance across concurrent threads is NOT structurally thread-safe by design (`neg_11` happened not to interleave `agent_1` before reassignment on tiny 200-row dataframes, but concurrent multi-second workloads on a shared instance remain unsafe).
8. **Deterministic Execution vs LLM Autonomy (`INFORMATIONAL`):** Works 100% offline with zero LLM API keys (`neg_09`), because routing and agent synthesis are purely deterministic rules (`no LLM calls` anywhere in `agents/orchestrator.py`). Calling it an "autonomous LLM agent system" would be inaccurate; it is a **deterministic stateful workflow orchestrated cleanly inside LangGraph**.
9. **Mandatory Evidence Gate Tests (Section 9.2):**
   - Empty dataset -> `MODEL_NOT_APPLICABLE` (**PASS**)
   - Missing irradiance -> `INSUFFICIENT_EVIDENCE` (**PASS**)
   - Synthetic provenance -> `provenance_verified: False` (`FURTHER_INVESTIGATION_REQUIRED` / `SUPPORTED_WITH_LIMITATIONS`) (**PASS**)
   - Wrong units (W as kW) -> ran ML models and flagged high CPDU persistence (`FURTHER_INVESTIGATION_REQUIRED`), did NOT reject units pre-inference (**PARTIAL**)
   - Excessive interval uncertainty / GPR epistemic std -> ignored by `agent_5` (**FAIL**)
   - Corrupt model artifact -> crashed (**FAIL**)

## 3. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| LG-01 | Real compiled `langgraph.StateGraph` + conditional edges + `MemorySaver` | **PASS** | `agents/orchestrator.py:170-783` + `test_langgraph_supervisor_retry_lifecycle_and_reports`. | LOW | Document clearly that `MemorySaver` is non-durable in-process memory. |
| LG-02 | LangChain `@tool` execution & DB persistence (`tool_executions`) | **PASS** | `neg_15_langchain_tools` + DB persistence verified across investigations. | LOW | Expand tools to dataset range checks and uncertainty audits. |
| LG-03 | Offline operation without LLM key (truthful autonomy labeling) | **PASS** | `neg_09_offline_no_llm_key` runs cleanly; deterministic logic accurately bounded. | INFORMATIONAL | Keep distinguishing deterministic LangGraph workflow vs LLM-assisted synthesis. |
| LG-04 | Safe failure handling on corrupted/tampered artifacts | **FAIL** | `neg_08_corrupt_artifact` crashed `agent_4` (`KeyError: 79`) at `orchestrator.py:405`. | **CRITICAL** | Verify SHA-256 against `ModelRecord.artifact_checksum` and wrap `joblib.load()` in `try/except` recording `FAILED` model execution cleanly. |
| LG-05 | Durable checkpoint recovery across process restarts | **FAIL** | `neg_10` confirmed fresh instance loses checkpoint state (`fresh_instance_state_exists_after_restart: False`). | HIGH | Adopt `langgraph-checkpoint-sqlite` (`SqliteSaver`) for durable pause/resume. |
| LG-06 | True retry recovery loop & runtime enforcement of `DEPRECATED` models | **FAIL** | `supervisor_retry_gate` only logs; `agent_4` executes `DEPRECATED` models; `hybrid_residual` depends on DB order. | HIGH | Filter `approval_status != "DEPRECATED"`, compute `physics_baseline` before ML loop, and move runtime `df_asset` per `thread_id`. |
| LG-07 | Evidence gate incorporates model uncertainty | **FAIL** | `agent_5` ignores `uncertainty_json` (`GPR std`, `conformal q_hat`). | HIGH | Add explicit epistemic uncertainty gate threshold inside `agent_5_evidence_gate`. |

