"""Chart data schema used by the rhythm-charting ML workflow.

A "chart" is the target structure the model learns to produce: a sparse
sequence of (time, lane) note events plus metadata (BPM, difficulty).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class ChartNote:
    time_seconds: float
    lane: int


@dataclass
class Chart:
    bpm: float
    difficulty: str
    notes: list[ChartNote] = field(default_factory=list)
    num_lanes: int = 4

    def to_dict(self) -> dict:
        return {
            "bpm": self.bpm,
            "difficulty": self.difficulty,
            "num_lanes": self.num_lanes,
            "notes": [asdict(n) for n in self.notes],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Chart":
        notes = [ChartNote(**n) for n in data.get("notes", [])]
        return cls(
            bpm=float(data["bpm"]),
            difficulty=str(data["difficulty"]),
            notes=notes,
            num_lanes=int(data.get("num_lanes", 4)),
        )

    @classmethod
    def load(cls, path: str | Path) -> "Chart":
        with open(path, "r", encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, indent=2)


@dataclass
class DatasetEntry:
    audio_path: str
    chart_path: str
    license_ok: bool = False
    note: str = ""
