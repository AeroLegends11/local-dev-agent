"""Training loop with checkpointing for the rhythm-charting baseline model.

Operates on pre-extracted (mel_spectrogram, labels) pairs so it can run
on tiny synthetic examples in tests without a real dataset or GPU.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .model import ChartingModel


@dataclass
class TrainingExample:
    mel_spectrogram: np.ndarray  # (n_mels, n_frames)
    labels: np.ndarray  # (num_lanes, n_frames)


@dataclass
class TrainingHistory:
    losses: list[float]
    checkpoint_path: str | None


def _pad_to_common_length(arrays: list[np.ndarray]) -> np.ndarray:
    max_len = max(a.shape[-1] for a in arrays)
    padded = []
    for a in arrays:
        pad_width = max_len - a.shape[-1]
        if pad_width > 0:
            a = np.pad(a, ((0, 0), (0, pad_width)))
        padded.append(a)
    return np.stack(padded, axis=0)


def train_model(
    examples: list[TrainingExample],
    *,
    num_epochs: int = 5,
    learning_rate: float = 1e-3,
    checkpoint_dir: str | Path | None = None,
    device: str = "cpu",
    seed: int = 0,
) -> tuple[ChartingModel, TrainingHistory]:
    if not examples:
        raise ValueError("train_model requires at least one training example")

    torch.manual_seed(seed)
    n_mels = examples[0].mel_spectrogram.shape[0]
    num_lanes = examples[0].labels.shape[0]

    model = ChartingModel(n_mels=n_mels, num_lanes=num_lanes).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=learning_rate)
    criterion = nn.BCEWithLogitsLoss()

    mel_batch = torch.tensor(
        _pad_to_common_length([e.mel_spectrogram for e in examples]), dtype=torch.float32
    ).to(device)
    label_batch = torch.tensor(
        _pad_to_common_length([e.labels for e in examples]), dtype=torch.float32
    ).to(device)

    losses: list[float] = []
    model.train()
    for _epoch in range(num_epochs):
        optimizer.zero_grad()
        logits = model(mel_batch)
        loss = criterion(logits, label_batch)
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))

    checkpoint_path = None
    if checkpoint_dir is not None:
        checkpoint_dir = Path(checkpoint_dir)
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        checkpoint_path = str(checkpoint_dir / "charting_model.pt")
        torch.save(
            {
                "model_state_dict": model.state_dict(),
                "n_mels": n_mels,
                "num_lanes": num_lanes,
            },
            checkpoint_path,
        )

    return model, TrainingHistory(losses=losses, checkpoint_path=checkpoint_path)


def load_checkpoint(checkpoint_path: str | Path, device: str = "cpu") -> ChartingModel:
    data = torch.load(checkpoint_path, map_location=device, weights_only=False)
    model = ChartingModel(n_mels=data["n_mels"], num_lanes=data["num_lanes"]).to(device)
    model.load_state_dict(data["model_state_dict"])
    model.eval()
    return model
