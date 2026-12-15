"""Git integration tool, built on top of the sandboxed terminal tool.

Provides the subset of git operations the agent needs: status, diff, add,
commit, branch, log, and revert (for rollback of agent-made changes).
Force-push and hard-reset are flagged as destructive by `tools.policy` and
require explicit approval, consistent with `terminal.py`.
"""
from __future__ import annotations

from pathlib import Path

from .terminal import CommandResult, TerminalTool


class GitTool:
    def __init__(self, project_root: str | Path):
        self.root = Path(project_root).resolve()
        self._terminal = TerminalTool(project_root)

    def _git(self, args: str, *, approved: bool = False) -> CommandResult:
        return self._terminal.run(f"git {args}", approved=approved)

    def init_if_needed(self) -> CommandResult:
        if (self.root / ".git").exists():
            return CommandResult(command="git init", returncode=0, stdout="already a repo", stderr="", timed_out=False)
        return self._git("init")

    def status(self) -> CommandResult:
        return self._git("status --porcelain")

    def diff(self, path: str | None = None) -> CommandResult:
        return self._git(f"diff -- {path}" if path else "diff")

    def add(self, path: str = ".") -> CommandResult:
        return self._git(f"add {path}")

    def commit(self, message: str) -> CommandResult:
        safe_message = message.replace('"', "'")
        return self._git(f'commit -m "{safe_message}" --allow-empty')

    def log(self, max_count: int = 20) -> CommandResult:
        return self._git(f"log -n {max_count} --oneline")

    def revert(self, commit_hash: str, *, approved: bool = False) -> CommandResult:
        return self._git(f"revert --no-edit {commit_hash}", approved=approved)

    def current_branch(self) -> str:
        result = self._git("rev-parse --abbrev-ref HEAD")
        return result.stdout.strip()


__all__ = ["GitTool"]
