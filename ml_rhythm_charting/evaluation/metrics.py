"""Evaluation utilities: held-out splits, repeated-pattern consistency, and
difficulty-scaling checks for generated/reference charts.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

import numpy as np

from ..dataset.schema import Chart

DIFFICULTY_ORDER = ["easy", "medium", "hard", "expert"]


def held_out_split(
    entries: list, val_fraction: float = 0.2, seed: int = 0
) -> tuple[list, list]:
    """Split a dataset into train/validation sets (shuffled, deterministic)."""
    if not 0 < val_fraction < 1:
        raise ValueError("val_fraction must be between 0 and 1")
    shuffled = list(entries)
    random.Random(seed).shuffle(shuffled)
    n_val = max(1, int(len(shuffled) * val_fraction)) if shuffled else 0
    return shuffled[n_val:], shuffled[:n_val]


def _find_repeated_segments(
    mel_spectrogram: np.ndarray, frame_times: np.ndarray, window_frames: int = 20
) -> list[tuple[int, int]]:
    """Find pairs of (start_frame_a, start_frame_b) windows that are highly
    similar, as a proxy for musically-repeated sections (e.g. chorus repeats).
    """
    n_frames = mel_spectrogram.shape[1]
    if n_frames < window_frames * 2:
        return []
    windows = [
        mel_spectrogram[:, i : i + window_frames]
        for i in range(0, n_frames - window_frames, window_frames)
    ]
    pairs = []
    for i in range(len(windows)):
        for j in range(i + 1, len(windows)):
            a, b = windows[i].flatten(), windows[j].flatten()
            denom = (np.linalg.norm(a) * np.linalg.norm(b)) or 1e-8
            similarity = float(np.dot(a, b) / denom)
            if similarity > 0.95:
                pairs.append((i * window_frames, j * window_frames))
    return pairs


def repeated_pattern_consistency(
    chart: Chart, mel_spectrogram: np.ndarray, frame_times: np.ndarray, window_frames: int = 20
) -> float:
    """Score how consistently the chart places notes in musically-repeated
    sections. 1.0 = identical note patterns in every repeated window pair
    found; 0.0 = no agreement. Returns 1.0 (vacuously) if no repeats found.
    """
    labels = _notes_to_frame_grid(chart, frame_times)
    pairs = _find_repeated_segments(mel_spectrogram, frame_times, window_frames)
    if not pairs:
        return 1.0

    n_frames = labels.shape[1]
    scores = []
    for start_a, start_b in pairs:
        end_a = min(start_a + window_frames, n_frames)
        end_b = min(start_b + window_frames, n_frames)
        length = min(end_a - start_a, end_b - start_b)
        if length <= 0:
            continue
        seg_a = labels[:, start_a : start_a + length]
        seg_b = labels[:, start_b : start_b + length]
        agreement = float(np.mean(seg_a == seg_b))
        scores.append(agreement)
    return float(np.mean(scores)) if scores else 1.0


def _notes_to_frame_grid(chart: Chart, frame_times: np.ndarray) -> np.ndarray:
    labels = np.zeros((chart.num_lanes, len(frame_times)), dtype=np.float32)
    for note in chart.notes:
        if not (0 <= note.lane < chart.num_lanes) or len(frame_times) == 0:
            continue
        idx = int(np.argmin(np.abs(frame_times - note.time_seconds)))
        labels[note.lane, idx] = 1.0
    return labels


@dataclass
class DifficultyScalingResult:
    monotonic: bool
    note_density_by_difficulty: dict


def difficulty_scaling_eval(charts: list[Chart]) -> DifficultyScalingResult:
    """Checks that note density (notes/second) increases with difficulty tier.

    Requires charts spanning multiple difficulty tiers for the same song.
    """
    density_by_tier: dict[str, float] = {}
    for chart in charts:
        if not chart.notes:
            continue
        duration = max(n.time_seconds for n in chart.notes) or 1.0
        density_by_tier[chart.difficulty] = len(chart.notes) / duration

    ordered_tiers = [t for t in DIFFICULTY_ORDER if t in density_by_tier]
    densities = [density_by_tier[t] for t in ordered_tiers]
    monotonic = all(b >= a for a, b in zip(densities, densities[1:])) if len(densities) > 1 else True

    return DifficultyScalingResult(monotonic=monotonic, note_density_by_difficulty=density_by_tier)
