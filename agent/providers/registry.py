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

_KNOWN_LOCAL_PROVIDERS = {"ollama", "mock", "routing"}


def get_provider(settings: Settings) -> ModelProvider:
    name = settings.provider

    if name == "ollama":
        return OllamaProvider(
            host=settings.ollama_host,
            timeout_seconds=settings.raw["ollama"].get("timeout_seconds", 300),
        )
    if name == "mock":
        return MockProvider()
    if name == "routing":
        return _build_routing_provider(settings)

    if name not in _KNOWN_LOCAL_PROVIDERS and not settings.remote_providers_enabled:
        raise ValueError(
            f"Provider '{name}' is not a built-in local provider. Set "
            "`remote_providers_enabled: true` in config.yaml to explicitly "
            "allow a remote/non-local provider."
        )

    raise ValueError(f"Unknown provider: {name}")


def _build_routing_provider(settings: Settings) -> ModelProvider:
    """Build the optional intelligent AI routing proxy.

    Local inference (Ollama) is always wired in as the mandatory fallback.
    The cloud provider (OpenRouter) is only constructed when routing mode
    is not "private" *and* the user has set `remote_providers_enabled:
    true`, since reaching it requires outbound internet access. No network
    call happens at construction time either way — only when a chat
    actually needs a cloud model.
    """
    from agent.providers.openrouter_provider import OpenRouterProvider
    from agent.routing.global_store import GlobalStore
    from agent.routing.router_provider import RoutingProvider

    routing_cfg = settings.raw.get("routing", {})
    local_provider = OllamaProvider(
        host=settings.ollama_host,
        timeout_seconds=settings.raw["ollama"].get("timeout_seconds", 300),
    )

    cloud_provider = None
    mode = routing_cfg.get("mode", "private")
    if mode != "private" and settings.remote_providers_enabled:
        openrouter_cfg = routing_cfg.get("openrouter", {})
        cloud_provider = OpenRouterProvider(
            base_url=openrouter_cfg.get("base_url", "https://openrouter.ai/api/v1"),
            api_key_env=openrouter_cfg.get("api_key_env", "OPENROUTER_API_KEY"),
        )

    state_db_path = routing_cfg.get("state_db_path")
    global_store = GlobalStore(state_db_path) if state_db_path else GlobalStore()

    privacy_cfg = routing_cfg.get("privacy", {})
    return RoutingProvider(
        local_provider=local_provider,
        cloud_provider=cloud_provider,
        global_store=global_store,
        mode=mode,
        zero_cost_mode=bool(routing_cfg.get("zero_cost_mode", True)),
        paid_authorized=bool(routing_cfg.get("paid_authorized", False)),
        max_paid_cost_usd_per_task=float(routing_cfg.get("max_paid_cost_usd_per_task", 0.0)),
        private_projects=privacy_cfg.get("private_projects", []),
        excluded_path_patterns=privacy_cfg.get("excluded_path_patterns"),
    )

