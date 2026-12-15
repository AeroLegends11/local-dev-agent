import tempfile
from pathlib import Path

from ml_rhythm_charting.dataset.schema import Chart
from ml_rhythm_charting.dataset.synthetic import generate_synthetic_pair
from ml_rhythm_charting.features.extract import align_labels_to_frames, extract_features
from ml_rhythm_charting.generation.generate import generate_chart
from ml_rhythm_charting.training.train import TrainingExample, train_model


def test_train_model_loss_decreases_and_checkpoint_saved():
    tmp = Path(tempfile.mkdtemp())
    entry = generate_synthetic_pair(tmp, duration_seconds=3.0, bpm=120.0)
    features = extract_features(entry.audio_path)
    chart = Chart.load(entry.chart_path)
    labels = align_labels_to_frames(chart, features.frame_times)

    example = TrainingExample(mel_spectrogram=features.mel_spectrogram, labels=labels)
    checkpoint_dir = tmp / "checkpoints"
    model, history = train_model(
        [example], num_epochs=20, checkpoint_dir=checkpoint_dir, seed=1
    )

    assert len(history.losses) == 20
    assert history.losses[-1] < history.losses[0]
    assert history.checkpoint_path is not None
    assert Path(history.checkpoint_path).exists()


def test_generate_chart_produces_sorted_notes_within_audio_duration():
    tmp = Path(tempfile.mkdtemp())
    entry = generate_synthetic_pair(tmp, duration_seconds=3.0, bpm=120.0)
    features = extract_features(entry.audio_path)
    chart = Chart.load(entry.chart_path)
    labels = align_labels_to_frames(chart, features.frame_times)

    example = TrainingExample(mel_spectrogram=features.mel_spectrogram, labels=labels)
    model, _ = train_model([example], num_epochs=40, seed=2)

    generated = generate_chart(model, entry.audio_path, difficulty="hard", threshold=0.3)
    times = [n.time_seconds for n in generated.notes]
    assert times == sorted(times)
    assert all(0 <= t <= 3.0 for t in times)
    assert generated.difficulty == "hard"
