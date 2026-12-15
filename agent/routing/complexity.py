"""Heuristic task-complexity estimation used to decide local vs. cloud.

This is intentionally simple and documented as a heuristic, not a trained
classifier — it only needs to roughly separate "quick, mechanical" asks
from "hard, multi-file reasoning" asks so Hybrid mode can save shared free
cloud quota for tasks that actually benefit from a stronger model.
"""
from __future__ import annotations

COMPLEX_KEYWORDS = (
    "refactor",
    "architecture",
    "redesign",
    "entire codebase",
    "whole project",
    "across the project",
    "migrate",
    "rewrite",
    "design a",
    "optimi",  # optimize/optimise
    "security",
    "race condition",
    "concurrency",
    "performance issue",
    "debug why",
    "root cause",
)

SIMPLE_KEYWORDS = (
    "typo",
    "rename",
    "add a comment",
    "format",
    "small fix",
    "one line",
    "quick fix",
)

COMPLEXITY_SIMPLE = "simple"
COMPLEXITY_MODERATE = "moderate"
COMPLEXITY_COMPLEX = "complex"


def estimate_complexity(goal: str) -> str:
    """Return one of "simple", "moderate", "complex" for a task goal string."""
    text = (goal or "").lower()
    word_count = len(text.split())

    if any(kw in text for kw in SIMPLE_KEYWORDS) and word_count < 40:
        return COMPLEXITY_SIMPLE

    complex_hits = sum(1 for kw in COMPLEX_KEYWORDS if kw in text)
    if complex_hits >= 1 or word_count > 120:
        return COMPLEXITY_COMPLEX

    if word_count <= 15:
        return COMPLEXITY_SIMPLE

    return COMPLEXITY_MODERATE
