"""Leakage-free PyTorch temporal deep learning models (LSTM, GRU, TCN, Transformer, PatchTST)."""
from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler
from torch.utils.data import DataLoader, TensorDataset


def make_leakage_free_sequences(
    df_partition: pd.DataFrame,
    features: list[str],
    target_col: str,
    seq_len: int = 12,
    stride: int = 1,
    max_gap_seconds: float = 900.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build sliding windows strictly inside an already-split partition, per inverter_id, without crossing timestamp gaps."""
    X_list: list[np.ndarray] = []
    y_list: list[np.ndarray] = []
    inv_list: list[str] = []

    group_col = "inverter_id" if "inverter_id" in df_partition else None
    groups = df_partition.groupby(group_col, sort=True) if group_col else [("ASSET", df_partition)]
    for inv_id, grp in groups:
        g = grp.sort_values("timestamp").reset_index(drop=True) if "timestamp" in grp else grp.reset_index(drop=True)
        if len(g) < seq_len:
            continue
        if "timestamp" in g:
            ts = pd.to_datetime(g["timestamp"], errors="coerce")
            gaps = ts.diff().dt.total_seconds().fillna(0.0).to_numpy(dtype=float) > max_gap_seconds
            seg_ids = np.cumsum(gaps)
        else:
            seg_ids = np.zeros(len(g), dtype=int)

        for _, seg in g.groupby(seg_ids, sort=False):
            if len(seg) < seq_len:
                continue
            arr_x = seg[features].to_numpy(dtype=np.float32)
            arr_y = seg[target_col].to_numpy(dtype=np.float32)
            for end_idx in range(seq_len - 1, len(seg), stride):
                start_idx = end_idx - seq_len + 1
                X_list.append(arr_x[start_idx : end_idx + 1])
                y_list.append(arr_y[end_idx])
                inv_list.append(str(inv_id))

    if not X_list:
        return np.empty((0, seq_len, len(features)), dtype=np.float32), np.empty((0,), dtype=np.float32), np.empty((0,), dtype=object)
    return np.stack(X_list), np.asarray(y_list, dtype=np.float32), np.asarray(inv_list, dtype=object)


class LSTMRegressor(nn.Module):
    def __init__(self, n_features: int, hidden_dim: int = 48, num_layers: int = 2, dropout: float = 0.15):
        super().__init__()
        self.lstm = nn.LSTM(
            n_features, hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0
        )
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(hidden_dim, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.lstm(x)
        return self.head(out[:, -1, :]).squeeze(-1)


class GRURegressor(nn.Module):
    def __init__(self, n_features: int, hidden_dim: int = 48, num_layers: int = 2, dropout: float = 0.15):
        super().__init__()
        self.gru = nn.GRU(
            n_features, hidden_dim, num_layers=num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0.0
        )
        self.head = nn.Sequential(nn.Dropout(dropout), nn.Linear(hidden_dim, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        out, _ = self.gru(x)
        return self.head(out[:, -1, :]).squeeze(-1)


class _Chomp1d(nn.Module):
    def __init__(self, chomp_size: int):
        super().__init__()
        self.chomp_size = chomp_size

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x[:, :, :-self.chomp_size].contiguous() if self.chomp_size > 0 else x


class _TemporalBlock(nn.Module):
    def __init__(self, in_ch: int, out_ch: int, kernel_size: int, dilation: int, dropout: float = 0.15):
        super().__init__()
        pad = (kernel_size - 1) * dilation
        self.net = nn.Sequential(
            nn.Conv1d(in_ch, out_ch, kernel_size, padding=pad, dilation=dilation),
            _Chomp1d(pad),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Conv1d(out_ch, out_ch, kernel_size, padding=pad, dilation=dilation),
            _Chomp1d(pad),
            nn.ReLU(),
            nn.Dropout(dropout),
        )
        self.downsample = nn.Conv1d(in_ch, out_ch, 1) if in_ch != out_ch else nn.Identity()
        self.relu = nn.ReLU()

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.relu(self.net(x) + self.downsample(x))


class TCNRegressor(nn.Module):
    """Causal dilated Temporal Convolutional Network with residual skip connections."""

    def __init__(self, n_features: int, channels: tuple[int, ...] = (32, 32, 32), kernel_size: int = 3, dropout: float = 0.15):
        super().__init__()
        layers = []
        in_c = n_features
        for i, out_c in enumerate(channels):
            layers.append(_TemporalBlock(in_c, out_c, kernel_size, dilation=2**i, dropout=dropout))
            in_c = out_c
        self.tcn = nn.Sequential(*layers)
        self.head = nn.Linear(in_c, 1)
        self.receptive_field = 1 + 2 * (kernel_size - 1) * sum(2**i for i in range(len(channels)))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # (B, T, F) -> (B, F, T)
        y = self.tcn(x.transpose(1, 2))
        return self.head(y[:, :, -1]).squeeze(-1)


class _PositionalEncoding(nn.Module):
    def __init__(self, d_model: int, max_len: int = 128):
        super().__init__()
        pe = torch.zeros(max_len, d_model)
        pos = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        div = torch.exp(torch.arange(0, d_model, 2).float() * (-math.log(10000.0) / d_model))
        pe[:, 0::2] = torch.sin(pos * div)
        if d_model > 1:
            pe[:, 1::2] = torch.cos(pos * div[: d_model // 2])
        self.register_buffer("pe", pe.unsqueeze(0))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.pe[:, : x.size(1), :]


class TransformerEncoderRegressor(nn.Module):
    """Encoder-only time-series Transformer with sinusoidal positional encoding."""

    def __init__(self, n_features: int, d_model: int = 48, nhead: int = 4, num_layers: int = 2, dropout: float = 0.15):
        super().__init__()
        self.proj = nn.Linear(n_features, d_model)
        self.pos = _PositionalEncoding(d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=d_model * 2, dropout=dropout, batch_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=num_layers)
        self.head = nn.Linear(d_model, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.pos(self.proj(x))
        h = self.encoder(h)
        return self.head(h[:, -1, :]).squeeze(-1)


class PatchTSTRegressor(nn.Module):
    """Patch-based time-series Transformer partitioning the window into non-overlapping temporal patches."""

    def __init__(self, n_features: int, seq_len: int = 12, patch_len: int = 4, d_model: int = 48, nhead: int = 4, dropout: float = 0.15):
        super().__init__()
        self.patch_len = patch_len
        self.n_patches = max(1, seq_len // patch_len)
        self.patch_proj = nn.Linear(patch_len * n_features, d_model)
        self.pos = _PositionalEncoding(d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=d_model * 2, dropout=dropout, batch_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=2)
        self.head = nn.Linear(d_model, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        bsz, t_len, n_feat = x.shape
        usable = self.n_patches * self.patch_len
        xp = x[:, t_len - usable :, :].reshape(bsz, self.n_patches, self.patch_len * n_feat)
        h = self.pos(self.patch_proj(xp))
        h = self.encoder(h)
        return self.head(h.mean(dim=1)).squeeze(-1)


class iTransformerRegressor(nn.Module):
    """Inverted Transformer (Liu et al. 2024): embeds each variate's time series as a token and applies variable-wise Self-Attention."""

    def __init__(self, n_features: int, seq_len: int = 12, d_model: int = 48, nhead: int = 4, num_layers: int = 2, dropout: float = 0.15):
        super().__init__()
        self.variate_embed = nn.Linear(seq_len, d_model)
        enc_layer = nn.TransformerEncoderLayer(
            d_model=d_model, nhead=nhead, dim_feedforward=d_model * 2, dropout=dropout, batch_first=True
        )
        self.encoder = nn.TransformerEncoder(enc_layer, num_layers=num_layers)
        self.head = nn.Sequential(nn.Flatten(start_dim=1), nn.Dropout(dropout), nn.Linear(n_features * d_model, 1))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # (B, T, F) -> (B, F, T): each variate becomes one token
        xv = x.transpose(1, 2)
        hv = self.encoder(self.variate_embed(xv))
        return self.head(hv).squeeze(-1)


class _GRN(nn.Module):
    """Gated Residual Network (Lim et al. 2021 Temporal Fusion Transformer building block)."""

    def __init__(self, in_dim: int, hidden_dim: int, out_dim: int, dropout: float = 0.15):
        super().__init__()
        self.fc1 = nn.Linear(in_dim, hidden_dim)
        self.elu = nn.ELU()
        self.fc2 = nn.Linear(hidden_dim, out_dim * 2)
        self.drop = nn.Dropout(dropout)
        self.skip = nn.Linear(in_dim, out_dim) if in_dim != out_dim else nn.Identity()
        self.norm = nn.LayerNorm(out_dim)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.drop(self.elu(self.fc1(x)))
        a, b = self.fc2(h).chunk(2, dim=-1)
        glu = a * torch.sigmoid(b)
        return self.norm(self.skip(x) + glu)


class TFTRegressor(nn.Module):
    """Temporal Fusion Transformer (Variable Selection + LSTM Local Encoder + Interpretable Attention + Quantile Heads)."""

    def __init__(self, n_features: int, d_model: int = 48, nhead: int = 4, dropout: float = 0.15):
        super().__init__()
        self.n_features = n_features
        self.vsn_weights = nn.Sequential(nn.Linear(n_features, n_features), nn.Softmax(dim=-1))
        self.in_grn = _GRN(n_features, d_model, d_model, dropout=dropout)
        self.lstm = nn.LSTM(d_model, d_model, num_layers=1, batch_first=True)
        self.attn = nn.MultiheadAttention(embed_dim=d_model, num_heads=nhead, dropout=dropout, batch_first=True)
        self.post_grn = _GRN(d_model, d_model, d_model, dropout=dropout)
        self.q_head = nn.Linear(d_model, 3)  # q10, q50, q90

    def forward_quantiles(self, x: torch.Tensor) -> torch.Tensor:
        w = self.vsn_weights(x)
        x_sel = x * w
        h = self.in_grn(x_sel)
        lstm_out, _ = self.lstm(h)
        attn_out, _ = self.attn(lstm_out, lstm_out, lstm_out)
        enriched = self.post_grn(attn_out[:, -1, :] + lstm_out[:, -1, :])
        q = self.q_head(enriched)
        # Enforce non-crossing quantiles via cumulative softplus offsets around median q50
        q50 = q[:, 1]
        q10 = q50 - nn.functional.softplus(q[:, 0])
        q90 = q50 + nn.functional.softplus(q[:, 2])
        return torch.stack([q10, q50, q90], dim=-1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.forward_quantiles(x)[:, 1]


class CNNLSTMRegressor(nn.Module):
    """1D Causal Convolution + LSTM sequence regressor."""

    def __init__(self, n_features: int, conv_ch: int = 32, hidden_dim: int = 48, dropout: float = 0.15):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv1d(n_features, conv_ch, kernel_size=3, padding=1),
            nn.ReLU(),
            nn.Dropout(dropout),
        )
        self.lstm = nn.LSTM(conv_ch, hidden_dim, num_layers=1, batch_first=True)
        self.head = nn.Linear(hidden_dim, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        c = self.conv(x.transpose(1, 2)).transpose(1, 2)
        out, _ = self.lstm(c)
        return self.head(out[:, -1, :]).squeeze(-1)


class PINNRegressor(nn.Module):
    """Physics-Informed Neural Network backbone pairing temporal representation with physical residual & monotonicity regularization."""

    def __init__(self, n_features: int, hidden_dim: int = 48, dropout: float = 0.1):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(n_features, hidden_dim),
            nn.Tanh(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, hidden_dim),
            nn.Tanh(),
            nn.Linear(hidden_dim, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x[:, -1, :]).squeeze(-1)


class _SeriesDecomp(nn.Module):
    """Moving-average seasonal/trend decomposition block (Autoformer / FEDformer)."""

    def __init__(self, kernel_size: int = 5):
        super().__init__()
        self.kernel_size = max(3, kernel_size | 1)
        self.pad = (self.kernel_size - 1) // 2
        self.avg = nn.AvgPool1d(kernel_size=self.kernel_size, stride=1)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        # x: (B, L, D)
        front = x[:, :1, :].repeat(1, self.pad, 1)
        end = x[:, -1:, :].repeat(1, self.pad, 1)
        padded = torch.cat([front, x, end], dim=1)
        trend = self.avg(padded.transpose(1, 2)).transpose(1, 2)
        seasonal = x - trend
        return seasonal, trend


class InformerRegressor(nn.Module):
    """Informer (Zhou et al., AAAI 2021): ProbSparse top-k KL query attention + 1D Conv distilling."""

    def __init__(self, n_features: int, d_model: int = 48, dropout: float = 0.15, factor: int = 3):
        super().__init__()
        self.proj = nn.Linear(n_features, d_model)
        self.pos_scale = nn.Parameter(torch.randn(1, 64, d_model) * 0.02)
        self.q_proj = nn.Linear(d_model, d_model)
        self.k_proj = nn.Linear(d_model, d_model)
        self.v_proj = nn.Linear(d_model, d_model)
        self.distill = nn.Sequential(
            nn.Conv1d(d_model, d_model, kernel_size=3, padding=1),
            nn.ELU(),
            nn.MaxPool1d(kernel_size=2, stride=2, ceil_mode=True),
        )
        self.norm1 = nn.LayerNorm(d_model)
        self.ff = nn.Sequential(nn.Linear(d_model, d_model * 2), nn.GELU(), nn.Dropout(dropout), nn.Linear(d_model * 2, d_model))
        self.norm2 = nn.LayerNorm(d_model)
        self.head = nn.Linear(d_model, 1)
        self.factor = factor

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        b, seq_len, _ = x.shape
        h = self.proj(x) + self.pos_scale[:, :seq_len, :]
        q, k, v = self.q_proj(h), self.k_proj(h), self.v_proj(h)
        scores = torch.matmul(q, k.transpose(-2, -1)) / math.sqrt(q.size(-1))
        # ProbSparse max-mean sparsity M(q_i, K) = max_j S_ij - mean_j S_ij
        m_top = scores.max(dim=-1).values - scores.mean(dim=-1)
        u = max(1, min(seq_len, int(self.factor * math.ceil(math.log(max(seq_len, 2))))))
        _, top_idx = torch.topk(m_top, k=u, dim=-1)
        # Active queries attend via softmax; inactive queries take V mean context
        attn_ctx = v.mean(dim=1, keepdim=True).expand_as(v).clone()
        q_top = torch.gather(q, 1, top_idx.unsqueeze(-1).expand(-1, -1, q.size(-1)))
        s_top = torch.matmul(q_top, k.transpose(-2, -1)) / math.sqrt(q.size(-1))
        w_top = torch.softmax(s_top, dim=-1)
        ctx_top = torch.matmul(w_top, v)
        attn_ctx.scatter_(1, top_idx.unsqueeze(-1).expand(-1, -1, v.size(-1)), ctx_top)
        h = self.norm1(h + attn_ctx)
        h = self.norm2(h + self.ff(h))
        # Distilling stage halves sequence length and pools salient temporal anchors
        d = self.distill(h.transpose(1, 2)).transpose(1, 2)
        return self.head(d[:, -1, :]).squeeze(-1)


class AutoformerRegressor(nn.Module):
    """Autoformer (Wu et al., NeurIPS 2021): Progressive series decomposition + FFT Auto-Correlation."""

    def __init__(self, n_features: int, d_model: int = 48, kernel_size: int = 5, dropout: float = 0.15):
        super().__init__()
        self.proj = nn.Linear(n_features, d_model)
        self.decomp1 = _SeriesDecomp(kernel_size=kernel_size)
        self.decomp2 = _SeriesDecomp(kernel_size=kernel_size)
        self.q_proj = nn.Linear(d_model, d_model)
        self.k_proj = nn.Linear(d_model, d_model)
        self.v_proj = nn.Linear(d_model, d_model)
        self.trend_proj = nn.Linear(d_model, d_model)
        self.ff = nn.Sequential(nn.Linear(d_model, d_model * 2), nn.GELU(), nn.Dropout(dropout), nn.Linear(d_model * 2, d_model))
        self.head = nn.Linear(d_model, 1)

    def _autocorr(self, q: torch.Tensor, k: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
        _, seq_len, _ = q.shape
        q_fft = torch.fft.rfft(q, dim=1)
        k_fft = torch.fft.rfft(k, dim=1)
        corr = torch.fft.irfft(q_fft * torch.conj(k_fft), n=seq_len, dim=1)
        lag_scores = corr.mean(dim=-1)  # (B, L)
        top_k = max(1, min(seq_len, int(2 * math.log(max(seq_len, 2)))))
        weights, delays = torch.topk(lag_scores, k=top_k, dim=-1)
        weights = torch.softmax(weights, dim=-1)
        out = torch.zeros_like(v)
        for i in range(top_k):
            d_i = delays[:, i]
            # Per-batch shift aggregation weighted by top-k normalized auto-correlation
            rolled = torch.stack([torch.roll(v[b], shifts=-int(d_i[b].item()), dims=0) for b in range(v.size(0))], dim=0)
            out = out + weights[:, i].view(-1, 1, 1) * rolled
        return out

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.proj(x)
        seas1, trend1 = self.decomp1(h)
        ac = self._autocorr(self.q_proj(seas1), self.k_proj(seas1), self.v_proj(seas1))
        seas2, trend2 = self.decomp2(seas1 + ac)
        refined_seas = seas2 + self.ff(seas2)
        combined = refined_seas + self.trend_proj(trend1 + trend2)
        return self.head(combined[:, -1, :]).squeeze(-1)


class FEDformerRegressor(nn.Module):
    """FEDformer (Zhou et al., ICML 2022): Frequency-Enhanced Decomposition with complex Fourier mode mixing."""

    def __init__(self, n_features: int, d_model: int = 48, modes: int = 6, kernel_size: int = 5, dropout: float = 0.15):
        super().__init__()
        self.proj = nn.Linear(n_features, d_model)
        self.decomp = _SeriesDecomp(kernel_size=kernel_size)
        self.modes = modes
        self.w_real = nn.Parameter(torch.randn(modes, d_model, d_model) * (1.0 / math.sqrt(d_model)))
        self.w_imag = nn.Parameter(torch.randn(modes, d_model, d_model) * (1.0 / math.sqrt(d_model)))
        self.trend_proj = nn.Linear(d_model, d_model)
        self.norm = nn.LayerNorm(d_model)
        self.ff = nn.Sequential(nn.Linear(d_model, d_model * 2), nn.GELU(), nn.Dropout(dropout), nn.Linear(d_model * 2, d_model))
        self.head = nn.Linear(d_model, 1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        _, seq_len, _ = x.shape
        h = self.proj(x)
        seas, trend = self.decomp(h)
        spec = torch.fft.rfft(seas, dim=1)
        m = min(self.modes, spec.size(1))
        out_spec = torch.zeros_like(spec)
        w = torch.complex(self.w_real[:m], self.w_imag[:m])  # (m, D, D)
        out_spec[:, :m, :] = torch.einsum("bmd,mdk->bmk", spec[:, :m, :], w)
        seas_freq = torch.fft.irfft(out_spec, n=seq_len, dim=1)
        seas_out = self.norm(seas + self.ff(seas_freq))
        combined = seas_out + self.trend_proj(trend)
        return self.head(combined[:, -1, :]).squeeze(-1)


def compute_smape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = np.maximum(np.abs(y_true) + np.abs(y_pred), 1e-3)
    return float(np.mean(200.0 * np.abs(y_true - y_pred) / denom))


def train_and_evaluate_dl_model(
    arch_name: str,
    model_fn: Any,
    df_train: pd.DataFrame,
    df_test: pd.DataFrame,
    features: list[str],
    target_col: str,
    artifact_path: Path,
    seq_len: int = 12,
    epochs: int = 18,
    batch_size: int = 128,
    lr: float = 1e-3,
    patience: int = 4,
    seed: int = 42,
    mono_feature_idx: int | None = None,
    lambda_phys: float = 0.1,
    max_gap_seconds: float | None = None,
) -> dict[str, Any]:
    """Train a temporal PyTorch model with chronological internal val split & zero test leakage."""
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    # Fit X and y scalers strictly on training partition (prevents Track B target offset instability)
    scaler = StandardScaler()
    y_scaler = StandardScaler()
    tr_scaled = df_train.copy()
    te_scaled = df_test.copy()
    tr_scaled[features] = scaler.fit_transform(df_train[features].to_numpy(dtype=np.float32))
    te_scaled[features] = scaler.transform(df_test[features].to_numpy(dtype=np.float32))
    tr_scaled[target_col] = y_scaler.fit_transform(df_train[[target_col]].to_numpy(dtype=np.float32)).ravel()
    y_mean = float(y_scaler.mean_[0])
    y_std = max(float(y_scaler.scale_[0]), 1e-6)

    # Chronological train/val split inside df_train BEFORE sequence creation
    split_val = max(seq_len * 2, int(len(tr_scaled) * 0.85))
    tr_sub, val_sub = tr_scaled.iloc[:split_val], tr_scaled.iloc[split_val:]

    gap_limit = float(max_gap_seconds) if max_gap_seconds is not None else 900.0
    if max_gap_seconds is None and "timestamp" in df_train:
        dt_med = pd.to_datetime(df_train["timestamp"], errors="coerce").diff().dt.total_seconds().median()
        if dt_med and not np.isnan(dt_med) and dt_med > 0:
            gap_limit = max(900.0, float(dt_med) * 3.0)

    stride_tr = 2 if len(tr_sub) > 18000 else 1
    X_tr, y_tr, _ = make_leakage_free_sequences(tr_sub, features, target_col, seq_len=seq_len, stride=stride_tr, max_gap_seconds=gap_limit)
    X_va, y_va, _ = make_leakage_free_sequences(val_sub, features, target_col, seq_len=seq_len, stride=1, max_gap_seconds=gap_limit)
    X_te, y_te, inv_te = make_leakage_free_sequences(te_scaled, features, target_col, seq_len=seq_len, stride=1, max_gap_seconds=gap_limit)

    model = model_fn(len(features)).to(device)
    param_count = int(sum(p.numel() for p in model.parameters() if p.requires_grad))

    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    tr_loader = DataLoader(TensorDataset(torch.from_numpy(X_tr), torch.from_numpy(y_tr)), batch_size=batch_size, shuffle=True)

    train_losses: list[float] = []
    val_losses: list[float] = []
    best_val = float("inf")
    best_state = None
    best_epoch = 0
    wait = 0

    X_va_t = torch.from_numpy(X_va).to(device)
    y_va_t = torch.from_numpy(y_va).to(device)

    t0 = time.perf_counter()
    for ep in range(1, epochs + 1):
        model.train()
        ep_loss = 0.0
        for bx, by in tr_loader:
            bx, by = bx.to(device), by.to(device)
            opt.zero_grad()
            if isinstance(model, TFTRegressor):
                q_pred = model.forward_quantiles(bx)
                qs = [0.1, 0.5, 0.9]
                p_loss = 0.0
                for qi, tau in enumerate(qs):
                    e = by - q_pred[:, qi]
                    p_loss = p_loss + torch.mean(torch.maximum(tau * e, (tau - 1.0) * e))
                loss = p_loss / 3.0 + loss_fn(q_pred[:, 1], by)
            elif isinstance(model, PINNRegressor) and mono_feature_idx is not None:
                bx_req = bx.clone().detach().requires_grad_(True)
                pred = model(bx_req)
                data_l = loss_fn(pred, by)
                grad_x = torch.autograd.grad(pred.sum(), bx_req, create_graph=True)[0]
                # Penalize negative derivative w.r.t primary driving physical input (e.g., irradiance or load)
                d_drive = grad_x[:, -1, mono_feature_idx]
                phys_l = torch.mean(torch.relu(-d_drive) ** 2)
                loss = data_l + lambda_phys * phys_l
            else:
                pred = model(bx)
                loss = loss_fn(pred, by)
            loss.backward()
            opt.step()
            ep_loss += float(loss.item()) * len(bx)
        train_mse = ep_loss / max(1, len(X_tr))
        train_losses.append(round(train_mse, 5))

        model.eval()
        with torch.no_grad():
            val_mse = float(loss_fn(model(X_va_t), y_va_t).item()) if len(X_va) else train_mse
        val_losses.append(round(val_mse, 5))

        if val_mse < best_val - 1e-4:
            best_val = val_mse
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            best_epoch = ep
            wait = 0
        else:
            wait += 1
            if wait >= patience:
                break

    train_s = round(time.perf_counter() - t0, 3)
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()

    t_inf = time.perf_counter()
    pinball_loss = None
    pi80_cov = None
    with torch.no_grad():
        xt_t = torch.from_numpy(X_te).to(device)
        if isinstance(model, TFTRegressor):
            q_norm = model.forward_quantiles(xt_t).cpu().numpy()
            q_phys = q_norm * y_std + y_mean
            preds_te = q_phys[:, 1]
            # Mean quantile pinball loss across q10, q50, q90
            pb = []
            for qi, tau in enumerate([0.1, 0.5, 0.9]):
                e = y_te - q_phys[:, qi]
                pb.append(float(np.mean(np.maximum(tau * e, (tau - 1.0) * e))))
            pinball_loss = round(float(np.mean(pb)), 4)
            pi80_cov = round(float(np.mean((y_te >= q_phys[:, 0]) & (y_te <= q_phys[:, 2]))), 4)
        else:
            preds_te_norm = model(xt_t).cpu().numpy()
            preds_te = preds_te_norm * y_std + y_mean
    inf_ms = round((time.perf_counter() - t_inf) * 1000.0, 2)

    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "arch": arch_name,
            "state_dict": model.state_dict(),
            "features": features,
            "seq_len": seq_len,
            "scaler_mean": scaler.mean_.tolist(),
            "scaler_scale": scaler.scale_.tolist(),
            "y_mean": y_mean,
            "y_std": y_std,
        },
        artifact_path,
    )

    err = preds_te - y_te
    per_inv_mae = {}
    for inv in sorted(set(inv_te.tolist())):
        m = inv_te == inv
        per_inv_mae[inv] = round(float(mean_absolute_error(y_te[m], preds_te[m])), 4)

    return {
        "metrics": {
            "mae": round(float(mean_absolute_error(y_te, preds_te)), 4),
            "rmse": round(float(mean_squared_error(y_te, preds_te) ** 0.5), 4),
            "r2": round(float(r2_score(y_te, preds_te)), 4),
            "smape_pct": round(compute_smape(y_te, preds_te), 3),
            "bias": round(float(np.mean(err)), 4),
            "median_ae": round(float(np.median(np.abs(err))), 4),
            "max_error": round(float(np.max(np.abs(err))), 4),
            "pinball_loss": pinball_loss,
            "pi80_coverage": pi80_cov,
            "per_asset_test_mae": per_inv_mae,
            "param_count": param_count,
            "train_s": train_s,
            "inference_ms": inf_ms,
            "seq_len": seq_len,
            "best_epoch": best_epoch,
            "device": str(device),
            "train_sequences": int(len(X_tr)),
            "test_sequences": int(len(X_te)),
        },
        "loss_curves": {"train_mse": train_losses, "val_mse": val_losses},
        "preds_te": preds_te,
        "y_te": y_te,
    }

