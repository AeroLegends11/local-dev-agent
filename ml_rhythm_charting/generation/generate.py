"""Generate an original chart from a trained checkpoint + input audio.

"Original" here means: notes are produced by the model's learned mapping
from audio features to lane probabilities, not copied from any reference
chart. Output is written as a Chart JSON file (see dataset/schema.py).
"""
from __future__ import annotations

import numpy as np
import torch

from ..dataset.schema import Chart, ChartNote
from ..features.extract import extract_features
from ..training.model import ChartingModel


def generate_chart(
    model: ChartingModel,
    audio_path: str,
    difficulty: str = "medium",
    threshold: float = 0.5,
    min_note_spacing_seconds: float = 0.08,
) -> Chart:
    features = extract_features(audio_path)
    mel = torch.tensor(features.mel_spectrogram, dtype=torch.float32).unsqueeze(0)

    model.eval()
    with torch.no_grad():
        logits = model(mel)
        probs = torch.sigmoid(logits)[0].numpy()  # (num_lanes, n_frames)

    num_lanes = probs.shape[0]
    notes: list[ChartNote] = []
    last_note_time_per_lane = {lane: -float("inf") for lane in range(num_lanes)}

    for lane in range(num_lanes):
        for frame_idx, prob in enumerate(probs[lane]):
            if prob < threshold:
                continue
            time = float(features.frame_times[frame_idx])
            if time - last_note_time_per_lane[lane] < min_note_spacing_seconds:
                continue
            notes.append(ChartNote(time_seconds=time, lane=lane))
            last_note_time_per_lane[lane] = time

    notes.sort(key=lambda n: n.time_seconds)
    return Chart(
        bpm=features.tempo_bpm,
        difficulty=difficulty,
        notes=notes,
        num_lanes=num_lanes,
    )
