from ml_rhythm_charting.dataset.schema import Chart, ChartNote
from ml_rhythm_charting.evaluation.metrics import (
    difficulty_scaling_eval,
    held_out_split,
    repeated_pattern_consistency,
)
import numpy as np


def test_held_out_split_is_deterministic_and_covers_all_entries():
    entries = list(range(10))
    train_a, val_a = held_out_split(entries, val_fraction=0.2, seed=42)
    train_b, val_b = held_out_split(entries, val_fraction=0.2, seed=42)
    assert train_a == train_b
    assert val_a == val_b
    assert sorted(train_a + val_a) == entries
    assert len(val_a) == 2


def test_repeated_pattern_consistency_is_1_for_perfectly_repeating_chart():
    # Two identical 20-frame windows of mel spectrogram -> should be
    # detected as a repeat; identical note labels -> consistency 1.0.
    n_frames = 40
    mel = np.tile(np.random.RandomState(0).rand(10, 20), (1, 2)).astype(np.float32)
    frame_times = np.linspace(0, 4, n_frames).astype(np.float32)
    notes = [ChartNote(time_seconds=float(frame_times[i]), lane=i % 4) for i in range(0, 20, 2)]
    notes += [ChartNote(time_seconds=float(frame_times[i + 20]), lane=(i) % 4) for i in range(0, 20, 2)]
    chart = Chart(bpm=120, difficulty="medium", notes=notes, num_lanes=4)

    score = repeated_pattern_consistency(chart, mel, frame_times, window_frames=20)
    assert score == 1.0


def test_difficulty_scaling_eval_detects_monotonic_density():
    easy = Chart(bpm=120, difficulty="easy", notes=[ChartNote(i, i % 4) for i in range(5)])
    hard = Chart(bpm=120, difficulty="hard", notes=[ChartNote(i * 0.5, i % 4) for i in range(20)])

    result = difficulty_scaling_eval([easy, hard])
    assert result.monotonic is True
    assert result.note_density_by_difficulty["hard"] > result.note_density_by_difficulty["easy"]


def test_difficulty_scaling_eval_detects_non_monotonic_density():
    easy = Chart(bpm=120, difficulty="easy", notes=[ChartNote(i * 0.1, i % 4) for i in range(50)])
    hard = Chart(bpm=120, difficulty="hard", notes=[ChartNote(i, i % 4) for i in range(5)])

    result = difficulty_scaling_eval([easy, hard])
    assert result.monotonic is False
