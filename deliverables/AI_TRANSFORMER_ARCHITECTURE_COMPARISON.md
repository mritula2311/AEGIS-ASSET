# AI TRANSFORMER ARCHITECTURE COMPARISON

**Implementations:** [`training/temporal_dl.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/training/temporal_dl.py) & [`training/experiments.py`](file:///d:/INTERNSHIP%20L&T/PV_Sentinel_Agentic_AI_Prototype/aegis_asset_intelligence/training/experiments.py)
**Benchmark Source:** `data/manifests/multi_asset_experiments_report.json` (CUDA-executed on identical leakage-free chronological 80/20 sequences, `seq_len=12`, gap-safe splitting).

---

## 1. Architectural Taxonomy Compared Side-by-Side (`10` DL / AI Transformer / PINN Models)

| Architecture | Tokenization & Attention Mechanism | Key Structural Strength | Key Industrial Limitation |
|---|---|---|---|
| **PatchTST** *(Nie et al. 2023)* | Segments `L=12` into `3` non-overlapping temporal patches (`patch_len=4`) | Smooths 5-min PV cloud jitter; **best DL model on `Zenodo 17775544` (`MAE=1.2006 kW`)** | Requires contiguous temporal windows |
| **Vanilla Transformer Encoder** | Full scaled dot-product self-attention $O(L^2)$ + sinusoidal PE | Strong short-window attention (`MAE=1.2322 kW` PV; `7.6465 °C` `ETTh2`) | Quadratic cost on long horizons |
| **CNN-LSTM** | Causal 1D Conv (`k=3`) + recurrent LSTM | Compact (`16,593–16,689` params) fast baseline (`9.5s` PV train) | Limited global cross-variate interaction |
| **Temporal Fusion Transformer (TFT)** | Variable Selection Softmax + `_GRN` gating + LSTM + MHA + monotonic `(q10,q50,q90)` | Built-in non-crossing Pinball quantiles (`Pinball=0.4059 kW` PV) | Uncalibrated intervals under strong seasonal shift (`45.3%` cov on `ETTh2`) |
| **Informer** *(Zhou et al., AAAI 2021)* | ProbSparse max-mean KL top-$u$ query attention + 1D Conv distilling | Lower theoretical attention complexity (`27k` params, `54.84%` PV `sMAPE`) | Sparse top-k distillation loses fine high-frequency PV ramps on short `L=12` |
| **iTransformer** *(Liu et al. 2024)* | Transposes `(B, L, F) -> (B, F, L)`: embeds each physical channel as a token | **#1 overall model on `ETTh2` (`MAE=7.4645 °C`, `R²=+0.2126`)** via `HUFL..LULL` cross-variate attention | Slightly higher PV MAE (`1.3181 kW`) vs temporal patching |
| **LSTM** | Recurrent sequence gate memory | Smooths temporal offsets (`7.9723 °C` `ETTh2`) | Slower sequential inference (`80.86 ms` PV batch) |
| **Autoformer** *(Wu et al., NeurIPS 2021)* | Progressive `_SeriesDecomp` + FFT Auto-Correlation phase lag aggregation | Explicit trend/seasonal split (`19,297` params) | Batch roll overhead slows inference (`1108–6060 ms`) and degrades short-window lag (`L=12`) |
| **FEDformer** *(Zhou et al., ICML 2022)* | Series decomposition + Frequency-Enhanced complex Fourier mode mixing (`modes=6`) | Very fast training (`5.4–8.0s`) and compact spectral filtering | Truncating to top Fourier modes underfits step ramps & summer thermal drift (`R²=-0.2885` `ETTh2`) |
| **PINN (Monotonic Physics Loss)** | `Tanh` MLP + $\lambda_{\text{phys}} \cdot \mathbb{E}[\text{ReLU}(-\partial\hat{y}/\partial G)^2]$ autograd penalty | Ultra-compact (`2,881` params, `1.36–2.97 ms` inference) & enforces non-negative irradiance/load slope | Lower capacity underfits multi-step diurnal/thermal lags when ambient temp is missing |

---

## 2. Live Quantitative Results Across PV (`Zenodo 17775544`) & Transformer (`ETTh2`)

| Architecture | Params (PV / ETTh2) | PV MAE (kW) | PV RMSE (kW) | PV R² | PV sMAPE (%) | ETTh2 MAE (°C) | ETTh2 RMSE (°C) | ETTh2 R² | ETTh2 sMAPE (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **PatchTST** | 39,745 / 39,553 | **1.2006** | **1.6101** | **0.8585** | 58.85% | 7.8491 | 10.0613 | 0.1104 | 33.77% |
| **Vanilla Transformer** | 38,449 / 38,401 | 1.2322 | 1.6341 | 0.8542 | 61.78% | 7.6465 | 10.0013 | 0.1210 | 33.11% |
| **CNN-LSTM** | 16,689 / 16,593 | 1.2459 | 1.6985 | 0.8425 | 61.68% | 8.0522 | 10.3559 | 0.0575 | 34.38% |
| **TFT (Quantile)** | 41,373 / 41,259 | 1.2648 | 1.7176 | 0.8390 | 62.31% | 8.1747 | 10.5966 | 0.0132 | 34.58% |
| **Informer (ProbSparse)** | 27,169 / 27,121 | 1.2996 | 1.7216 | 0.8382 | 54.84% | 8.1908 | 10.6539 | 0.0025 | 34.67% |
| **iTransformer** | 38,977 / 38,929 | 1.3181 | 1.7946 | 0.8242 | 57.44% | **7.4645** | **9.4655** | **0.2126** | **32.83%** |
| **LSTM** | 30,193 / 30,001 | 1.3444 | 1.8446 | 0.8143 | **54.66%** | 7.9723 | 10.3330 | 0.0617 | 34.01% |
| **PINN** | 2,881 / 2,833 | 1.4588 | 1.9216 | 0.7984 | 64.72% | 10.0137 | 12.3898 | -0.3490 | 39.69% |
| **Autoformer** | 19,297 / 19,249 | 1.5024 | 1.9762 | 0.7868 | 67.31% | 10.6803 | 12.8594 | -0.4532 | 41.00% |
| **FEDformer** | 39,985 / 39,937 | 1.5640 | 2.0897 | 0.7616 | 67.68% | 9.7814 | 12.1085 | -0.2885 | 38.68% |

**Why AI Transformers Are Excluded from `NASA BESS Zenodo 22964185`:** At only `636` total cycles across `4` cells (`132–168` cycles/cell), high-parameter attention networks violate sample-efficiency requirements (`O(10^4)` parameters vs `~470` training cycles); low-variance `Gaussian Process Regression` (`MAE=0.2956%`) dominates rigorously under `LOBO` validation.

