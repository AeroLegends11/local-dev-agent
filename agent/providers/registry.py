"""Provider registry/factory driven by config.

This is the single place allowed to import concrete provider backends.
Core agent code should call `get_provider(settings)` and depend only on
the `ModelProvider` interface from `agent.providers.base`.
"""
from __future__ import annotations

from agent.config import Settings

from .base import ModelProvider
from .mock_provider import MockProvider
from .ollama_provider import OllamaProvider

_KNOWN_LOCAL_PROVIDERS = {"ollama", "mock"}


def get_provider(settings: Settings) -> ModelProvider:
    name = settings.provider

    if name == "ollama":
        return OllamaProvider(
            host=settings.ollama_host,
            timeout_seconds=settings.raw["ollama"].get("timeout_seconds", 300),
        )
    if name == "mock":
        return MockProvider()

    if name not in _KNOWN_LOCAL_PROVIDERS and not settings.remote_providers_enabled:
        raise ValueError(
            f"Provider '{name}' is not a built-in local provider. Set "
            "`remote_providers_enabled: true` in config.yaml to explicitly "
            "allow a remote/non-local provider."
        )

    raise ValueError(f"Unknown provider: {name}")
