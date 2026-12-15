import tempfile
from pathlib import Path

from ml_rhythm_charting.dataset.schema import Chart, ChartNote, DatasetEntry
from ml_rhythm_charting.dataset.validate import validate_entry, validate_manifest
from ml_rhythm_charting.dataset.synthetic import generate_synthetic_pair


def test_chart_roundtrip_json():
    chart = Chart(bpm=120.0, difficulty="medium", notes=[ChartNote(1.0, 0), ChartNote(1.5, 1)])
    tmp = Path(tempfile.mkdtemp()) / "chart.json"
    chart.save(tmp)
    loaded = Chart.load(tmp)
    assert loaded.bpm == 120.0
    assert len(loaded.notes) == 2
    assert loaded.notes[1].lane == 1


def test_validate_entry_rejects_missing_license_flag():
    tmp = Path(tempfile.mkdtemp())
    entry = generate_synthetic_pair(tmp, duration_seconds=1.0)
    entry.license_ok = False
    result = validate_entry(entry)
    assert result.ok is False
    assert any("license_ok" in e for e in result.errors)


def test_validate_entry_accepts_valid_synthetic_pair():
    tmp = Path(tempfile.mkdtemp())
    entry = generate_synthetic_pair(tmp, duration_seconds=1.0)
    result = validate_entry(entry)
    assert result.ok is True
    assert result.errors == []


def test_validate_entry_flags_missing_files():
    entry = DatasetEntry(audio_path="/no/such/audio.wav", chart_path="/no/such/chart.json", license_ok=True)
    result = validate_entry(entry)
    assert result.ok is False
    assert len(result.errors) >= 2


def test_validate_manifest_reports_per_entry():
    tmp = Path(tempfile.mkdtemp())
    good = generate_synthetic_pair(tmp, name="good", duration_seconds=1.0)
    bad = DatasetEntry(audio_path="missing.wav", chart_path="missing.json", license_ok=True)
    results = validate_manifest([good, bad])
    assert results[0].ok is True
    assert results[1].ok is False
