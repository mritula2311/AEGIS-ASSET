# 5. Deep-Learning Audit — PyTorch (`DEEP_LEARNING_AUDIT.md`)

**Source Audited:** `training/temporal_dl.py`, `training/train_models.py`, `_audit_part4_deep_details.json` | **Verdict:** **PARTIAL**

## 1. Architecture & Configuration Inspection

| Architecture | Actual PyTorch Class | Params (Zen / Syn) | Input Shape | Output / True Horizon | Positional / Attention / Causal Details |
|---|---|---|---|---|---|
| **LSTM** | `LSTMRegressor` (`temporal_dl.py:47`) | 30,193 / 31,345 | `(B, 12, F)` | `(B,)` — **Horizon 0** (`y[end_idx]`) | 2-layer `nn.LSTM`, `hidden=48`, `dropout=0.15`, Linear head on `out[:, -1, :]`. |
| **GRU** | `GRURegressor` (`temporal_dl.py:60`) | 22,657 / 23,521 | `(B, 12, F)` | `(B,)` — **Horizon 0** (`y[end_idx]`) | 2-layer `nn.GRU`, `hidden=48`, `dropout=0.15`, Linear head on `out[:, -1, :]`. |
| **TCN** | `TCNRegressor` (`temporal_dl.py:103`) | 16,769 / 17,537 | `(B, 12, F)` | `(B,)` — **Horizon 0** | **Causal**: `_Chomp1d((k-1)*d)` removes future padding; 3 blocks (`channels=(32,32,32)`, `dilation=1,2,4`), receptive field = `29` > `seq_len=12`. |
| **Encoder Transformer** | `TransformerEncoderRegressor` (`temporal_dl.py:138`) | 38,449 / 38,737 | `(B, 12, F)` | `(B,)` — **Horizon 0** | Sinusoidal `_PositionalEncoding`, 2 `TransformerEncoderLayer(d=48, nhead=4)` layers. **No causal attention mask** (bi-directional within past window `[t-11..t]`). |
| **PatchTST** | `PatchTSTRegressor` (`temporal_dl.py:157`) | 39,745 / 40,897 | `(B, 12, F)` | `(B,)` — **Horizon 0** | Splits 12 steps into `3` non-overlapping patches of length `4`, projects to `d=48`, `2`-layer Transformer encoder, global mean-pool head. Note: channel-mixing (not channel-independent as original Nie et al. PatchTST). |
| **TFT** | — | — | — | — | **NOT IMPLEMENTED** (`pytorch-forecasting` not installed). |
| **PINN** | — | — | — | — | **NOT IMPLEMENTED** (no physics PDE/ODE residual loss inside PyTorch training loop). |

- **Training Setup:** `MSELoss`, `AdamW(lr=1e-3, weight_decay=1e-4)`, `batch_size=128`, `epochs=16` (passed in `train_models.py:602`), `patience=4`, `seed=42`, CUDA `RTX 5060` (`device="cuda"`), `StandardScaler` on `features` only (**target `y` is unscaled**).

## 2. Independent Reproduction & Fairness Audit
- **Artifact Verification:** All `10` `.pt` weights (`5` Zenodo + `5` Synthetic) reloaded on CPU (`map_location="cpu"`) and reproduced saved card metrics within `<= 0.008` MAE:
  - **Zenodo `ac_power_kw`:** `PatchTST` `MAE=1.2986, R²=0.8109` (card `1.2907 / 0.8182`) > `Transformer` `1.3071 / 0.8067` > `GRU` `1.3701 / 0.7856` > `TCN` `1.4611 / 0.7562` > `LSTM` `1.4623 / 0.7688`. All 5 trail boosted trees (`GB MAE=0.9749, R²=0.8521`).
  - **Synthetic `junction_temp_c`:** `Transformer` `MAE=1.8302, R²=0.8222`, `PatchTST` `1.8408 / 0.8203`, `TCN` `2.3203 / 0.7198`, **`LSTM` `4.6298 / R²=-0.0373`**, **`GRU` `4.6330 / R²=-0.0393`**.
- **Root Cause of `LSTM`/`GRU` Failure (`R² ≈ -0.04`) on Track B (`_audit_part4_deep_details.json`):** Because `junction_temp_c` is unscaled (`~50–80 °C`), initial `MSE ≈ 665` requires `>16` epochs at `lr=1e-3` for LSTM/GRU recurrent projections; loss monotonically fell from `665 -> 32.0` (`val_mse: 40.1`) at epoch 16 without converging.
- **Temporal Leakage & Metadata Findings:**
  1. `temporal_dl.py:208`: Chronological split `tr_sub / val_sub` (`85/15`) and `df_train / df_test` (`80/20`) happen **BEFORE** `make_leakage_free_sequences`, and sequences **never** cross `inverter_id` boundaries (`test_leakage_audit_dl_sequences_and_model_cards`).
  2. **CRITICAL DEFECT (`DL-01` — Cross-Gap Sliding Windows):** `make_leakage_free_sequences` does **NOT** check `timestamp.diff()` before constructing 12-step windows! On Zenodo `17775544`, there are **`1,079 – 1,120` gaps > 3×5 min per inverter** (overnight jumps + the 2-month Winter→Spring and 1-month Spring→Summer jumps). Windows span directly across multi-hour/multi-month gaps as if rows were contiguous 5-minute steps.
  3. **DEFECT (`DL-02` — Mislabeled Prediction Horizon):** `train_models.py:622` writes `"horizon": 1` into every DL `.card.json`, whereas `temporal_dl.py:39` predicts `y_list.append(arr_y[end_idx])`, which is contemporaneous **horizon = 0** estimation at the final step of `X[end-11..end]`.
  4. **Fairness & Multi-Seed Stability (`DL-03`):** Single random seed (`42`) only — no multi-seed variance benchmark; `agent_4` (`orchestrator.py:398`) does **NOT** execute `.pt` inference live (only echoes offline metrics).

## 3. Traceability Table

| Req ID | Requirement | Classification | Evidence | Severity | Recommended Correction |
|---|---|---|---|---|---|
| DL-01 | Leakage-free sequence split before windowing | **PASS** | `temporal_dl.py:208-215` + `audit_part2_ml_dl_uq.py` (`0` train/test overlap, per-inverter grouping). | LOW | None. |
| DL-02 | Gap-free temporal window construction | **FAIL** | `make_leakage_free_sequences` ignores `1,079–1,120` timestamp discontinuities per inverter in Zenodo `17775544`. | HIGH | Split into contiguous segments whenever `timestamp.diff() > pd.Timedelta("15min")` before windowing. |
| DL-03 | Target standardization & convergence (`LSTM`/`GRU` Track B) | **FAIL** | Unscaled `junction_temp_c` prevented convergence (`R²=-0.039` at epoch 16). | MEDIUM | Fit target `StandardScaler` on `tr_sub` (or use `epochs>=40` / Huber loss). |
| DL-04 | Accurate horizon metadata (`horizon=0` vs `1`) | **FAIL** | `train_models.py:622` records `"horizon": 1` while `temporal_dl.py:39` predicts `arr_y[end_idx]` (`h=0`). | MEDIUM | Fix card metadata to `"horizon": 0` (or shift `arr_y[end_idx + 1]` for true 1-step forecasting). |
| DL-05 | TFT & PINN honest status | **PASS (honestly unimplemented)** | Explicitly absent (`pytorch-forecasting` not installed); documented as `NOT IMPLEMENTED`. | INFORMATIONAL | Implement later if multi-horizon static/known-future forecasting is needed. |
| DL-06 | Live DL inference in Agent 4 | **FAIL** | `agents/orchestrator.py:397-400` logs `"OFFLINE_EVALUATED_PT_ARTIFACT"` without running loaded `.pt` model. | MEDIUM | Add PyTorch `.pt` sequence inference helper in `agent_4`. |

