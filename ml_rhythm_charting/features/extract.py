"""Audio feature extraction for the rhythm-charting model.

Extracts a mel-spectrogram (the model input) and onset/tempo features
(used by evaluation for repeated-pattern/beat-grid analysis), and aligns
chart notes to feature frames to produce training labels.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..dataset.schema import Chart

DEFAULT_SAMPLE_RATE = 22050
DEFAULT_HOP_LENGTH = 512
DEFAULT_N_MELS = 40


@dataclass
class AudioFeatures:
    mel_spectrogram: np.ndarray  # shape (n_mels, n_frames)
    onset_strength: np.ndarray  # shape (n_frames,)
    frame_times: np.ndarray  # shape (n_frames,), seconds
    tempo_bpm: float
    sample_rate: int
    hop_length: int


def extract_features(
    audio_path: str,
    sample_rate: int = DEFAULT_SAMPLE_RATE,
    hop_length: int = DEFAULT_HOP_LENGTH,
    n_mels: int = DEFAULT_N_MELS,
) -> AudioFeatures:
    import librosa

    y, sr = librosa.load(audio_path, sr=sample_rate, mono=True)
    mel = librosa.feature.melspectrogram(
        y=y, sr=sr, hop_length=hop_length, n_mels=n_mels
    )
    mel_db = librosa.power_to_db(mel, ref=np.max)
    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop_length)
    tempo, _ = librosa.beat.beat_track(onset_envelope=onset_env, sr=sr, hop_length=hop_length)
    tempo_bpm = float(tempo if np.isscalar(tempo) else tempo[0])

    n_frames = mel_db.shape[1]
    frame_times = librosa.frames_to_time(
        np.arange(n_frames), sr=sr, hop_length=hop_length
    )

    return AudioFeatures(
        mel_spectrogram=mel_db.astype(np.float32),
        onset_strength=onset_env.astype(np.float32)[:n_frames],
        frame_times=frame_times.astype(np.float32),
        tempo_bpm=tempo_bpm,
        sample_rate=sr,
        hop_length=hop_length,
    )


def align_labels_to_frames(chart: Chart, frame_times: np.ndarray) -> np.ndarray:
    """Build a (num_lanes, n_frames) binary label matrix from chart notes.

    Each note is assigned to the nearest feature frame in time.
    """
    n_frames = len(frame_times)
    labels = np.zeros((chart.num_lanes, n_frames), dtype=np.float32)
    if n_frames == 0:
        return labels
    for note in chart.notes:
        if not (0 <= note.lane < chart.num_lanes):
            continue
        frame_idx = int(np.argmin(np.abs(frame_times - note.time_seconds)))
        labels[note.lane, frame_idx] = 1.0
    return labels
