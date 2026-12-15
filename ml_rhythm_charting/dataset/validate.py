"""Dataset manifest validation for paired audio/chart entries.

Enforces, per entry:
- An explicit `license_ok: true` flag confirming the user has rights to
  use the audio and chart (this repo bundles no third-party datasets).
- Both files exist on disk.
- The chart JSON matches the expected schema.
- All chart note timestamps fall within the audio's duration.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .schema import Chart, DatasetEntry


@dataclass
class ValidationResult:
    entry: DatasetEntry
    ok: bool
    errors: list[str]


def _audio_duration_seconds(audio_path: str) -> float | None:
    try:
        import soundfile as sf

        info = sf.info(audio_path)
        return info.frames / float(info.samplerate)
    except Exception:
        return None


def validate_entry(entry: DatasetEntry) -> ValidationResult:
    errors: list[str] = []

    if not entry.license_ok:
        errors.append(
            "license_ok is not set to true — refusing to use this entry. "
            "Only use audio/chart data you are authorized to use."
        )

    audio_path = Path(entry.audio_path)
    chart_path = Path(entry.chart_path)

    if not audio_path.exists():
        errors.append(f"Audio file not found: {audio_path}")
    if not chart_path.exists():
        errors.append(f"Chart file not found: {chart_path}")

    chart = None
    if chart_path.exists():
        try:
            chart = Chart.load(chart_path)
        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            errors.append(f"Chart file failed schema validation: {exc}")

    if chart is not None and audio_path.exists():
        duration = _audio_duration_seconds(str(audio_path))
        if duration is not None:
            out_of_range = [n for n in chart.notes if n.time_seconds > duration]
            if out_of_range:
                errors.append(
                    f"{len(out_of_range)} note(s) occur after the audio ends "
                    f"(duration={duration:.2f}s)"
                )

    return ValidationResult(entry=entry, ok=not errors, errors=errors)


def validate_manifest(entries: list[DatasetEntry]) -> list[ValidationResult]:
    return [validate_entry(e) for e in entries]


def load_manifest(path: str | Path) -> list[DatasetEntry]:
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    return [DatasetEntry(**item) for item in raw]
