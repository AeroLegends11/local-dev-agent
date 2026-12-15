"""Synthetic audio/chart generator for tests and the `demo` CLI command.

Produces a click-track style WAV (sine beeps on a beat grid) plus a
reference chart with notes aligned to that same beat grid — entirely
synthetic, so it never touches copyrighted material.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..dataset.schema import Chart, ChartNote, DatasetEntry


def generate_synthetic_pair(
    out_dir: str | Path,
    name: str = "synthetic",
    duration_seconds: float = 6.0,
    bpm: float = 120.0,
    sample_rate: int = 22050,
    num_lanes: int = 4,
    seed: int = 0,
) -> DatasetEntry:
    import soundfile as sf

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_path = out_dir / f"{name}.wav"
    chart_path = out_dir / f"{name}.chart.json"

    rng = np.random.default_rng(seed)
    beat_interval = 60.0 / bpm
    n_samples = int(duration_seconds * sample_rate)
    t = np.linspace(0, duration_seconds, n_samples, endpoint=False)
    audio = 0.05 * np.sin(2 * np.pi * 220 * t)  # quiet background tone

    beat_times = np.arange(0, duration_seconds, beat_interval)
    click_duration = 0.05
    notes = []
    for i, beat_time in enumerate(beat_times):
        start = int(beat_time * sample_rate)
        end = min(n_samples, start + int(click_duration * sample_rate))
        if start < n_samples:
            click_t = np.linspace(0, click_duration, max(0, end - start), endpoint=False)
            audio[start:end] += 0.8 * np.sin(2 * np.pi * 880 * click_t) * np.exp(-30 * click_t)
        lane = int(rng.integers(0, num_lanes))
        notes.append(ChartNote(time_seconds=float(beat_time), lane=lane))

    sf.write(str(audio_path), audio.astype(np.float32), sample_rate)

    chart = Chart(bpm=bpm, difficulty="medium", notes=notes, num_lanes=num_lanes)
    chart.save(chart_path)

    return DatasetEntry(
        audio_path=str(audio_path),
        chart_path=str(chart_path),
        license_ok=True,
        note="Synthetic click-track data generated for testing; not real music.",
    )
