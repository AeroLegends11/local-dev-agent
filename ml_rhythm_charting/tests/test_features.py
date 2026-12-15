import tempfile
from pathlib import Path

import numpy as np

from ml_rhythm_charting.dataset.schema import Chart
from ml_rhythm_charting.dataset.synthetic import generate_synthetic_pair
from ml_rhythm_charting.features.extract import align_labels_to_frames, extract_features


def test_extract_features_on_synthetic_audio():
    tmp = Path(tempfile.mkdtemp())
    entry = generate_synthetic_pair(tmp, duration_seconds=2.0, bpm=120.0)

    features = extract_features(entry.audio_path)
    assert features.mel_spectrogram.shape[0] == 40  # n_mels
    assert features.mel_spectrogram.shape[1] == len(features.frame_times)
    assert features.tempo_bpm > 0


def test_align_labels_to_frames_places_notes_near_their_time():
    tmp = Path(tempfile.mkdtemp())
    entry = generate_synthetic_pair(tmp, duration_seconds=2.0, bpm=120.0)
    features = extract_features(entry.audio_path)
    chart = Chart.load(entry.chart_path)

    labels = align_labels_to_frames(chart, features.frame_times)
    assert labels.shape == (chart.num_lanes, len(features.frame_times))
    # Every note should produce at least one labeled frame.
    assert labels.sum() >= 1
    # The nearest frame to the first note's time should be flagged for its lane.
    first_note = chart.notes[0]
    nearest_frame = int(np.argmin(np.abs(features.frame_times - first_note.time_seconds)))
    assert labels[first_note.lane, nearest_frame] == 1.0
