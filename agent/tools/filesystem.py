"""Sandboxed filesystem tool.

Every path is resolved against a fixed project root and rejected if it
would escape that root (via `..`, symlinks, or absolute paths outside it).
Overwrites of existing files and deletes require approval via
`agent.tools.policy`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .policy import ApprovalRequired, classify_file_delete, classify_file_write, enforce


class PathEscapeError(ValueError):
    """Raised when a requested path would escape the project sandbox."""


@dataclass
class WriteResult:
    path: str
    previous_content: str | None
    bytes_written: int


class FilesystemTool:
    def __init__(self, project_root: str | Path):
        self.root = Path(project_root).resolve()

    def _resolve(self, relative_path: str) -> Path:
        candidate = (self.root / relative_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError:
            raise PathEscapeError(
                f"Path '{relative_path}' escapes project root '{self.root}'"
            )
        return candidate

    def list_dir(self, relative_path: str = ".") -> list[str]:
        target = self._resolve(relative_path)
        if not target.exists():
            return []
        return sorted(p.name for p in target.iterdir())

    def read_file(self, relative_path: str) -> str:
        target = self._resolve(relative_path)
        if not target.exists():
            raise FileNotFoundError(relative_path)
        return target.read_text(encoding="utf-8", errors="replace")

    def write_file(
        self, relative_path: str, content: str, *, approved: bool = False
    ) -> WriteResult:
        target = self._resolve(relative_path)
        exists = target.exists()
        previous = target.read_text(encoding="utf-8", errors="replace") if exists else None
        decision = classify_file_write(
            path_exists=exists, is_overwrite_without_diff=exists
        )
        enforce(decision, approved=approved or not exists)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return WriteResult(
            path=str(target.relative_to(self.root)),
            previous_content=previous,
            bytes_written=len(content.encode("utf-8")),
        )

    def delete_file(self, relative_path: str, *, approved: bool = False) -> str | None:
        target = self._resolve(relative_path)
        if not target.exists():
            return None
        decision = classify_file_delete()
        enforce(decision, approved=approved)
        previous = target.read_text(encoding="utf-8", errors="replace")
        target.unlink()
        return previous

    def restore_file(self, relative_path: str, previous_content: str | None) -> None:
        """Roll back a write/delete using content captured before the change."""
        target = self._resolve(relative_path)
        if previous_content is None:
            if target.exists():
                target.unlink()
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(previous_content, encoding="utf-8")


__all__ = ["FilesystemTool", "WriteResult", "PathEscapeError", "ApprovalRequired"]
