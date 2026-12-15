"""Task, budget, and checkpoint dataclasses for resumable agent execution."""
from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class Budget:
    max_steps: int = 60
    max_seconds: int = 60 * 60 * 8
    started_at: float = field(default_factory=time.time)
    steps_taken: int = 0

    def exceeded(self) -> tuple[bool, str]:
        if self.steps_taken >= self.max_steps:
            return True, f"Reached max_steps budget ({self.max_steps})"
        elapsed = time.time() - self.started_at
        if elapsed >= self.max_seconds:
            return True, f"Reached max_seconds budget ({self.max_seconds}s)"
        return False, ""

    def record_step(self) -> None:
        self.steps_taken += 1


@dataclass
class TaskState:
    task_id: int
    project_id: int
    goal: str
    cancelled: bool = False

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "project_id": self.project_id,
            "goal": self.goal,
            "cancelled": self.cancelled,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TaskState":
        return cls(**data)
