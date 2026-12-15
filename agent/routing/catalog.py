"""Model catalog discovery and capability scoring for the routing proxy.

Discovery is read-only metadata (model id, context length, pricing) via
``OpenRouterProvider.fetch_catalog()``. Scoring is a simple, documented
heuristic — there is no access to real benchmark leaderboards from inside
this app, so capability is estimated from context size and keyword hints
in the model id/description (e.g. "coder", "instruct").
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ModelCatalogEntry:
    provider: str
    model_id: str
    context_length: int | None
    pricing_prompt_usd: float | None  # per-token price, 0.0 == free
    pricing_completion_usd: float | None
    capability_score: float
    is_free: bool
    raw_label: str = ""


def _to_float(value) -> float | None:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


_CODING_HINTS = ("coder", "code", "coding", "deepseek", "qwen", "codestral")
_REASONING_HINTS = ("instruct", "reasoning", "chat", "r1", "o1", "think")


def score_capability(model_id: str, context_length: int | None) -> float:
    """Heuristic 0-100 capability score. Documented as approximate —
    not a substitute for real benchmarks, which aren't available locally."""
    text = model_id.lower()
    score = 10.0
    score += min((context_length or 4096) / 1000.0, 40.0)  # cap context contribution
    if any(h in text for h in _CODING_HINTS):
        score += 20.0
    if any(h in text for h in _REASONING_HINTS):
        score += 10.0
    # Larger parameter counts are sometimes encoded in the id (e.g. "70b").
    for token in text.replace(":", "-").split("-"):
        if token.endswith("b") and token[:-1].replace(".", "", 1).isdigit():
            try:
                params_b = float(token[:-1])
                score += min(params_b / 4.0, 20.0)
            except ValueError:
                pass
    return round(score, 1)


def parse_catalog(raw_entries: list[dict], provider_name: str = "openrouter") -> list[ModelCatalogEntry]:
    """Turn OpenRouter's raw /models response entries into catalog entries."""
    entries: list[ModelCatalogEntry] = []
    for item in raw_entries:
        model_id = item.get("id") or item.get("name")
        if not model_id:
            continue
        pricing = item.get("pricing") or {}
        prompt_price = _to_float(pricing.get("prompt"))
        completion_price = _to_float(pricing.get("completion"))
        context_length = item.get("context_length")
        is_free = (
            (prompt_price is not None and prompt_price == 0.0)
            and (completion_price is not None and completion_price == 0.0)
        ) or model_id.endswith(":free")
        entries.append(
            ModelCatalogEntry(
                provider=provider_name,
                model_id=model_id,
                context_length=context_length,
                pricing_prompt_usd=prompt_price,
                pricing_completion_usd=completion_price,
                capability_score=score_capability(model_id, context_length),
                is_free=is_free,
                raw_label=item.get("name", model_id),
            )
        )
    return entries


def filter_free_models(entries: list[ModelCatalogEntry]) -> list[ModelCatalogEntry]:
    return [e for e in entries if e.is_free]


def rank_for_task(entries: list[ModelCatalogEntry], complexity: str) -> list[ModelCatalogEntry]:
    """Rank candidate models best-first for a given task complexity.

    Simple tasks mildly prefer smaller/cheaper-context models (faster,
    less shared free-tier quota used); complex tasks prefer the highest
    capability score outright.
    """
    if complexity == "simple":
        return sorted(entries, key=lambda e: (-1 * _simple_fit(e), -e.capability_score))
    return sorted(entries, key=lambda e: -e.capability_score)


def _simple_fit(entry: ModelCatalogEntry) -> float:
    # Prefer "good enough" models with at least 8k context for simple
    # tasks, without necessarily needing the single highest scorer.
    if entry.capability_score >= 40:
        return 1.0
    return 0.0
