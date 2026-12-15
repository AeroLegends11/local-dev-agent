"""Sandboxed terminal execution tool.

Commands always run with `cwd` fixed to the project root (or a subpath of
it), with a timeout, and with output captured rather than streamed to a
real TTY. Commands matching destructive patterns require approval.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .policy import classify_shell_command, enforce
from .policy import redact_secrets


@dataclass
class CommandResult:
    command: str
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool


class TerminalTool:
    def __init__(self, project_root: str | Path, default_timeout_seconds: int = 120):
        self.root = Path(project_root).resolve()
        self.default_timeout_seconds = default_timeout_seconds

    def run(
        self,
        command: str,
        *,
        cwd_relative: str = ".",
        timeout_seconds: int | None = None,
        approved: bool = False,
    ) -> CommandResult:
        decision = classify_shell_command(command)
        enforce(decision, approved=approved)

        cwd = (self.root / cwd_relative).resolve()
        if not str(cwd).startswith(str(self.root)):
            raise ValueError("cwd_relative escapes the project sandbox")

        timed_out = False
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout_seconds or self.default_timeout_seconds,
            )
            stdout, stderr, returncode = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = exc.stdout or ""
            stderr = (exc.stderr or "") + "\n[process timed out and was terminated]"
            returncode = -1

        return CommandResult(
            command=command,
            returncode=returncode,
            stdout=redact_secrets(stdout),
            stderr=redact_secrets(stderr),
            timed_out=timed_out,
        )


__all__ = ["TerminalTool", "CommandResult"]
