"""A small baseline model: per-frame multi-label lane prediction.

This is intentionally simple (a few 1D conv layers over the mel-spectrogram
time axis) — a real project would likely want a larger/ transformer-based
model once a real authorized dataset is available. The point here is a
correct, trainable, checkpointable architecture, not state-of-the-art
accuracy.
"""
from __future__ import annotations

import torch
from torch import nn


class ChartingModel(nn.Module):
    def __init__(self, n_mels: int = 40, num_lanes: int = 4, hidden_channels: int = 32):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(n_mels, hidden_channels, kernel_size=5, padding=2),
            nn.ReLU(),
            nn.Conv1d(hidden_channels, hidden_channels, kernel_size=5, padding=2),
            nn.ReLU(),
        )
        self.head = nn.Conv1d(hidden_channels, num_lanes, kernel_size=1)

    def forward(self, mel_spectrogram: torch.Tensor) -> torch.Tensor:
        """mel_spectrogram: (batch, n_mels, n_frames) -> logits (batch, num_lanes, n_frames)."""
        features = self.net(mel_spectrogram)
        return self.head(features)
