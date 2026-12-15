"""Destructive-operation approval policy and secret redaction.

This is the single gate every tool must pass through before mutating the
filesystem, git history, or running a shell command that could delete /
overwrite data outside an explicit, reviewable diff.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SECRET_PATTERNS = [
    re.compile(r"(?i)api[_-]?key\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?i)secret\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{30,}"),
    re.compile(r"-----BEGIN (RSA|OPENSSH|EC|DSA) PRIVATE KEY-----"),
]

DESTRUCTIVE_SHELL_PATTERNS = [
    re.compile(r"\brm\s+-rf\b"),
    re.compile(r"\bdel\s+/[sf]\b", re.IGNORECASE),
    re.compile(r"\bformat\b", re.IGNORECASE),
    re.compile(r"\bgit\s+push\s+.*--force\b"),
    re.compile(r"\bgit\s+reset\s+--hard\b"),
]


class ApprovalRequired(Exception):
    """Raised when an operation needs explicit user/policy approval."""


@dataclass
class PolicyDecision:
    allowed: bool
    requires_approval: bool
    reason: str = ""


def redact_secrets(text: str) -> str:
    redacted = text
    for pattern in SECRET_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


def classify_shell_command(command: str) -> PolicyDecision:
    for pattern in DESTRUCTIVE_SHELL_PATTERNS:
        if pattern.search(command):
            return PolicyDecision(
                allowed=True,
                requires_approval=True,
                reason=f"Command matches destructive pattern: {pattern.pattern}",
            )
    return PolicyDecision(allowed=True, requires_approval=False)


def classify_file_write(path_exists: bool, is_overwrite_without_diff: bool) -> PolicyDecision:
    if path_exists and is_overwrite_without_diff:
        return PolicyDecision(
            allowed=True,
            requires_approval=True,
            reason="Overwriting an existing file without a reviewed diff.",
        )
    return PolicyDecision(allowed=True, requires_approval=False)


def classify_file_delete() -> PolicyDecision:
    return PolicyDecision(allowed=True, requires_approval=True, reason="File deletion.")


def enforce(decision: PolicyDecision, *, approved: bool) -> None:
    """Raise ApprovalRequired if the decision needs approval and none was given."""
    if decision.requires_approval and not approved:
        raise ApprovalRequired(decision.reason)
