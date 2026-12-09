# AEGIS Asset Intelligence v3.1 — Known Limitations & Unimplemented Capabilities

Per strict scientific & engineering honesty boundaries, the following limitations apply to AEGIS v3.1:

1. **No Measured Field Thermal or IGBT Fatigue Data:** Zenodo `17775544` contains AC power and weather telemetry (`67,096` rows), not heatsink temperature, IGBT junction temperature $T_j$, DC bus power, or manufacturer Coffin-Manson curves. Thermal ML/hybrid metrics belong strictly to the isolated `SYNTHETIC_PROXY` benchmark (`synthetic_pv_benchmark`), and RUL/Miner damage remains blocked (`BLOCKED_MISSING_FATIGUE_CURVE`).
2. **No Verified Asset Geographical Coordinates:** Neither Zenodo `17775544` nor the synthetic benchmark ships plant latitude/longitude coordinates. `/fleet` renders Leaflet with an explicit location-unavailable state instead of inventing markers.
3. **Transformer & BESS Modules Are `DEVELOPMENT_UNCONFIGURED`:** `TransformerModule` and `BESSModule` implement isolated domain schemas and applicability rejection checks cleanly, awaiting validated public Transformer (IEC/DGA) and BESS datasets and models.
4. **Scientific Modeling Items Retained From v3.0 Training Artifacts (Preserved Without Retraining Models):**
   - Existing `.card.json` / `.pt` DL models (`models/artifacts/`) were preserved untouched; thus historical card items noted in `audit/independent_v3_audit/` (such as `research/ablation_b0_b8.py` B7/B8 oracle `true_sf` reference, Track B sequential classifier split, DL `horizon: 1` card field, and Zenodo `+4.0h` floor-hour rounding) remain documented visibly in the UI (e.g., AEGMO Ablation Transparency Alert) until a dedicated retraining phase updates the model artifacts.
   - `TFT` and `PINN` remain **NOT IMPLEMENTED**.
5. **Checkpointing Persistence:** `InvestigationOrchestrator` still uses in-process `MemorySaver` (`SqliteSaver` / `PostgresSaver` recommended before horizontally scaling multiple FastAPI workers).
6. **Direct PyTorch `.pt` Inference:** `POST /api/v1/models/{id}/predict` supports live inference on all tabular `.joblib` models; PyTorch `.pt` sequence models display persisted offline metrics & learning curves in Model Lab.
7. **Deterministic Agent Synthesis:** Multi-agent orchestration executes deterministic LangGraph nodes and LangChain `@tool` calls without requiring external LLM API keys.

