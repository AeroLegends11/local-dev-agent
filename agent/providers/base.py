"""Model-independent provider interface.

Every inference backend (local Ollama, a mock for tests, or an optional
remote provider) implements this interface. Core agent code must depend
only on this module, never on a concrete backend.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class ChatResponse:
    content: str
    model: str
    raw: dict | None = None
    provider: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    cost_usd: float = 0.0


@dataclass
class ModelInfo:
    name: str
    size_bytes: int | None = None
    quantization: str | None = None


class ModelProvider(Protocol):
    """Interface every inference backend must implement."""

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float = 0.2,
        num_ctx: int | None = None,
    ) -> ChatResponse:
        ...

    def list_models(self) -> list[ModelInfo]:
        ...

    def is_available(self) -> bool:
        ...


class ProviderError(RuntimeError):
    """Raised when a provider cannot fulfil a request (e.g. daemon down)."""


class ModelUnavailableError(ProviderError):
    """Raised when a specific requested model is not available right now
    (not installed locally, or temporarily delisted/down remotely)."""


class RateLimitedError(ProviderError):
    """Raised when a remote provider rejects a request due to rate limits
    or free-tier quota exhaustion. Callers should treat this as transient
    and fall back to another model/provider rather than failing the task."""


class BillableRequestBlocked(ProviderError):
    """Raised when zero-cost mode would otherwise be violated: the only
    available/selected model carries a non-zero price and paid processing
    was not explicitly authorized."""
