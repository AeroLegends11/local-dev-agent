"""The four user-selectable AI routing operating modes."""
from __future__ import annotations

from enum import Enum


class RoutingMode(str, Enum):
    #: Never leave the machine. Local Ollama only, regardless of task
    #: complexity or free-cloud availability. The safe default.
    PRIVATE = "private"

    #: Prefer free cloud-hosted models when available and the content
    #: passes privacy checks; otherwise fall back to local. Never billable.
    FREE_PERFORMANCE = "free_performance"

    #: Mix of local and free cloud, chosen per-task by estimated
    #: complexity (simple tasks stay local to save shared free quota,
    #: complex tasks prefer free cloud models for stronger reasoning).
    #: Never billable.
    HYBRID = "hybrid"

    #: Like Hybrid, but may additionally use paid models *if and only if*
    #: the user has explicitly disabled zero-cost mode and authorized
    #: paid processing (and stayed under any configured budget cap).
    PAID_PERFORMANCE = "paid_performance"


MODE_DESCRIPTIONS: dict[str, str] = {
    RoutingMode.PRIVATE.value: (
        "Private — everything stays on this PC. Nothing is ever sent to "
        "the internet. Slowest option on weak hardware, but fully private."
    ),
    RoutingMode.FREE_PERFORMANCE.value: (
        "Free Performance — uses free cloud AI models when available for "
        "better quality, otherwise your local model. Never costs money."
    ),
    RoutingMode.HYBRID.value: (
        "Hybrid — simple tasks run locally, harder tasks use a free cloud "
        "model when available. Never costs money."
    ),
    RoutingMode.PAID_PERFORMANCE.value: (
        "Optional Paid Performance — may use paid cloud models for the "
        "hardest tasks, but only after you explicitly turn off zero-cost "
        "mode and authorize spending. Off by default."
    ),
}

ALL_MODES = [m.value for m in RoutingMode]


def is_valid_mode(value: str) -> bool:
    return value in ALL_MODES
