"""Decide which provider/model should serve a given request.

This is pure decision logic with no I/O, so it is fully unit-testable
without any network/Ollama/OpenRouter access.
"""
from __future__ import annotations

from dataclasses import dataclass

from .catalog import ModelCatalogEntry, rank_for_task
from .modes import RoutingMode


@dataclass
class RoutingDecision:
    provider: str  # "ollama" | "openrouter"
    model: str
    reason: str
    is_billable: bool = False


def select_target(
    *,
    mode: str,
    complexity: str,
    privacy_ok: bool,
    free_catalog: list[ModelCatalogEntry],
    paid_catalog: list[ModelCatalogEntry],
    local_model: str,
    local_available: bool,
    is_rate_limited,  # Callable[[str, str], bool]
    zero_cost_mode: bool,
    paid_authorized: bool,
) -> RoutingDecision:
    """Pick a (provider, model) pair. Always returns a decision — the
    caller (RoutingProvider) still needs to try it and fall back to the
    next-best option if the actual network call fails."""

    if not privacy_ok:
        return RoutingDecision(
            provider="ollama",
            model=local_model,
            reason="Privacy policy requires local-only processing for this content.",
        )

    if mode == RoutingMode.PRIVATE.value:
        return RoutingDecision(
            provider="ollama", model=local_model, reason="Private mode: local-only by design."
        )

    # Hybrid: simple tasks stay local to save shared free-tier quota.
    if mode == RoutingMode.HYBRID.value and complexity == "simple" and local_available:
        return RoutingDecision(
            provider="ollama",
            model=local_model,
            reason="Hybrid mode: task looks simple, using local model to save free cloud quota.",
        )

    usable_free = [
        e for e in free_catalog if not is_rate_limited(e.provider, e.model_id)
    ]
    if usable_free:
        best = rank_for_task(usable_free, complexity)[0]
        return RoutingDecision(
            provider=best.provider,
            model=best.model_id,
            reason=f"{mode}: selected free cloud model (capability score {best.capability_score}).",
        )

    if mode == RoutingMode.PAID_PERFORMANCE.value and not zero_cost_mode and paid_authorized:
        usable_paid = [e for e in paid_catalog if not is_rate_limited(e.provider, e.model_id)]
        if usable_paid:
            best = rank_for_task(usable_paid, complexity)[0]
            return RoutingDecision(
                provider=best.provider,
                model=best.model_id,
                reason=(
                    f"Paid Performance mode: no free/local option sufficed, using "
                    f"authorized paid model (capability score {best.capability_score})."
                ),
                is_billable=True,
            )

    if local_available:
        return RoutingDecision(
            provider="ollama",
            model=local_model,
            reason="No free (or authorized paid) cloud model available; falling back to local.",
        )

    # Last resort: still return something deterministic rather than raising,
    # so the caller gets a clear "local model unavailable" error instead of
    # a selector-internal exception.
    return RoutingDecision(
        provider="ollama",
        model=local_model,
        reason="No providers available (local daemon unreachable, no usable cloud models).",
    )
