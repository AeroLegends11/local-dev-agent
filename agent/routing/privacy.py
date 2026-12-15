"""Privacy controls for the routing proxy.

These checks decide whether a given task's content is allowed to leave
the machine at all, independent of the selected routing mode. If any
check fails, the router must force local inference — this function is
the single gate every outbound request passes through.
"""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import Path

from agent.tools.policy import SECRET_PATTERNS

DEFAULT_EXCLUDED_PATH_PATTERNS = [
    "*.env",
    "*.env.*",
    "*secret*",
    "*secrets*",
    "*credential*",
    "*password*",
    "*.pem",
    "*.key",
    "id_rsa*",
    "*.p12",
    "*.pfx",
]


@dataclass
class PrivacyDecision:
    allowed: bool
    reason: str = ""


def contains_secret_like_content(text: str) -> bool:
    """Reuse the same secret heuristics as the filesystem/terminal policy
    gate instead of maintaining a second copy of these patterns."""
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def path_matches_excluded_pattern(path_text: str, patterns: list[str]) -> bool:
    name = Path(path_text).name.lower()
    full = path_text.lower()
    return any(
        fnmatch.fnmatch(name, pat.lower()) or fnmatch.fnmatch(full, pat.lower())
        for pat in patterns
    )


def is_project_marked_private(root_path: str, private_projects: list[str]) -> bool:
    if not private_projects:
        return False
    try:
        resolved = str(Path(root_path).expanduser().resolve())
    except OSError:
        resolved = str(root_path)
    for entry in private_projects:
        entry_resolved = str(Path(entry).expanduser())
        if resolved == entry_resolved or resolved.startswith(entry_resolved.rstrip("/") + "/"):
            return True
    return False


def check_privacy(
    *,
    combined_text: str,
    root_path: str | None,
    private_projects: list[str] | None = None,
    excluded_path_patterns: list[str] | None = None,
) -> PrivacyDecision:
    """Decide whether `combined_text` (the prompt/context about to be sent
    to a cloud provider) is safe to transmit externally.

    Fails closed: on any ambiguity this should be called with the most
    conservative (fullest) text available, and any positive match blocks
    the request rather than silently redacting it, since silent
    redaction could still leak sensitive file content around the match.
    """
    private_projects = private_projects or []
    excluded_path_patterns = excluded_path_patterns or DEFAULT_EXCLUDED_PATH_PATTERNS

    if root_path and is_project_marked_private(root_path, private_projects):
        return PrivacyDecision(
            allowed=False,
            reason=f"Project '{root_path}' is marked private in routing.privacy.private_projects.",
        )

    if contains_secret_like_content(combined_text):
        return PrivacyDecision(
            allowed=False,
            reason="Content looks like it contains a secret/credential/private key.",
        )

    for token in combined_text.split():
        cleaned = token.strip("`'\"()[],:;")
        if ("/" in cleaned or "\\" in cleaned) and path_matches_excluded_pattern(
            cleaned, excluded_path_patterns
        ):
            return PrivacyDecision(
                allowed=False,
                reason=f"Content references an excluded path pattern: {cleaned}",
            )

    return PrivacyDecision(allowed=True)
