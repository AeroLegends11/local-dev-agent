"""RoutingProvider: the optional intelligent AI routing proxy.

Implements the same ``agent.providers.base.ModelProvider`` interface as
every other backend, so it is a drop-in replacement from the point of
view of ``agent.core.planner``/``agent.core.executor`` — no agent-engine
code is duplicated or forked for routing. It internally wraps:

- a local ``OllamaProvider`` (always the fallback, and the *only* option
  in Private mode or whenever privacy checks fail).
- an optional cloud provider (``OpenRouterProvider``) used only when the
  selected mode allows it, the content passes privacy checks, and (for
  paid models) the user has explicitly disabled zero-cost mode.
"""
from __future__ import annotations

import logging

from agent.providers.base import (
    BillableRequestBlocked,
    ChatMessage,
    ChatResponse,
    ModelInfo,
    ProviderError,
    RateLimitedError,
)

from .catalog import filter_free_models, parse_catalog
from .complexity import estimate_complexity
from .global_store import GlobalStore
from .privacy import check_privacy
from .selector import select_target

logger = logging.getLogger("agent.routing")


class RoutingProvider:
    name = "routing"

    def __init__(
        self,
        *,
        local_provider,
        cloud_provider=None,
        global_store: GlobalStore | None = None,
        mode: str = "private",
        zero_cost_mode: bool = True,
        paid_authorized: bool = False,
        max_paid_cost_usd_per_task: float = 0.0,
        private_projects: list[str] | None = None,
        excluded_path_patterns: list[str] | None = None,
    ):
        self.local_provider = local_provider
        self.cloud_provider = cloud_provider
        self.global_store = global_store or GlobalStore()
        self.mode = mode
        self.zero_cost_mode = zero_cost_mode
        self.paid_authorized = paid_authorized
        self.max_paid_cost_usd_per_task = max_paid_cost_usd_per_task
        self.private_projects = private_projects or []
        self.excluded_path_patterns = excluded_path_patterns
        self._task_key: str | None = None
        self._root_path: str | None = None

    def bind_context(self, *, task_key: str | None, root_path: str | None) -> None:
        """Called by the server before running a task so the router knows
        which project/task this conversation belongs to (for privacy
        checks and for persisting the active model across model
        switches). A no-op for every other provider, so this doesn't
        leak routing-specific concepts into the executor."""
        self._task_key = task_key
        self._root_path = root_path

    # -- catalog -------------------------------------------------------------
    def refresh_catalog(self) -> bool:
        """Fetch the latest free/paid model list from the cloud provider.
        Safe to call with no internet access: failures are logged and
        swallowed so the app stays fully functional offline."""
        if self.cloud_provider is None:
            return False
        try:
            raw = self.cloud_provider.fetch_catalog()
            entries = parse_catalog(raw, provider_name=self.cloud_provider.name)
            self.global_store.save_catalog(entries)
            return True
        except ProviderError as exc:
            logger.info("Routing catalog refresh skipped (offline or unavailable): %s", exc)
            return False

    # -- ModelProvider interface ----------------------------------------------
    def is_available(self) -> bool:
        if self.local_provider.is_available():
            return True
        return self.cloud_provider is not None and self.cloud_provider.is_available()

    def list_models(self) -> list[ModelInfo]:
        models = list(self.local_provider.list_models())
        for entry in filter_free_models(self.global_store.load_catalog()):
            models.append(ModelInfo(name=f"{entry.provider}:{entry.model_id} (free)"))
        return models

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float = 0.2,
        num_ctx: int | None = None,
    ) -> ChatResponse:
        local_model = model
        combined_text = "\n".join(m.content for m in messages)
        goal_text = messages[-1].content if messages else ""
        complexity = estimate_complexity(goal_text)

        privacy_decision = check_privacy(
            combined_text=combined_text,
            root_path=self._root_path,
            private_projects=self.private_projects,
            excluded_path_patterns=self.excluded_path_patterns,
        )

        catalog = self.global_store.load_catalog()
        free_catalog = filter_free_models(catalog)
        paid_catalog = [e for e in catalog if not e.is_free]

        decision = select_target(
            mode=self.mode,
            complexity=complexity,
            privacy_ok=privacy_decision.allowed,
            free_catalog=free_catalog,
            paid_catalog=paid_catalog,
            local_model=local_model,
            local_available=self.local_provider.is_available(),
            is_rate_limited=self.global_store.is_rate_limited,
            zero_cost_mode=self.zero_cost_mode,
            paid_authorized=self.paid_authorized,
        )

        if not privacy_decision.allowed and self.mode != "private":
            logger.info("Routing forced local for this request: %s", privacy_decision.reason)

        if decision.is_billable:
            if self.zero_cost_mode:
                # Defensive double-check: the selector should never return
                # a billable decision while zero-cost mode is on, but this
                # is the hard stop that actually prevents any spend.
                raise BillableRequestBlocked(
                    "Zero-cost mode is enabled; refusing a billable request."
                )
            spent_so_far = self.global_store.total_cost_usd()
            if self.max_paid_cost_usd_per_task and spent_so_far >= self.max_paid_cost_usd_per_task:
                decision.provider = "ollama"
                decision.model = local_model
                decision.is_billable = False
                decision.reason = "Paid budget cap reached; falling back to local."

        candidates = self._build_fallback_chain(decision, free_catalog, local_model)

        last_error: Exception | None = None
        for candidate in candidates:
            try:
                response = self._attempt(candidate, messages, temperature, num_ctx)
                self._record_success(candidate, response)
                return response
            except RateLimitedError as exc:
                logger.warning("Rate limited on %s/%s, trying next option: %s", *candidate, exc)
                self.global_store.mark_rate_limited(candidate[0], candidate[1])
                last_error = exc
            except ProviderError as exc:
                logger.warning("Provider %s/%s unavailable, trying next option: %s", *candidate, exc)
                last_error = exc

        raise ProviderError(
            f"All routing candidates failed (mode={self.mode}): {last_error}"
        ) from last_error

    def _build_fallback_chain(self, decision, free_catalog, local_model) -> list[tuple[str, str]]:
        chain: list[tuple[str, str]] = [(decision.provider, decision.model)]
        if decision.provider != "ollama":
            for entry in free_catalog:
                pair = (entry.provider, entry.model_id)
                if pair not in chain:
                    chain.append(pair)
        if ("ollama", local_model) not in chain:
            chain.append(("ollama", local_model))
        return chain

    def _attempt(self, candidate: tuple[str, str], messages, temperature, num_ctx) -> ChatResponse:
        provider_name, model_id = candidate
        if provider_name == "ollama":
            response = self.local_provider.chat(
                messages, model=model_id, temperature=temperature, num_ctx=num_ctx
            )
            response.provider = "ollama"
            return response
        if self.cloud_provider is None:
            raise ProviderError(f"No cloud provider configured for '{provider_name}'")
        response = self.cloud_provider.chat(
            messages, model=model_id, temperature=temperature, num_ctx=num_ctx
        )
        response.cost_usd = self._estimate_cost(provider_name, model_id, response)
        return response

    def _estimate_cost(self, provider_name: str, model_id: str, response: ChatResponse) -> float:
        catalog = {e.model_id: e for e in self.global_store.load_catalog(provider_name)}
        entry = catalog.get(model_id)
        if entry is None or entry.is_free:
            return 0.0
        prompt_tokens = response.prompt_tokens or 0
        completion_tokens = response.completion_tokens or 0
        return round(
            prompt_tokens * (entry.pricing_prompt_usd or 0.0)
            + completion_tokens * (entry.pricing_completion_usd or 0.0),
            6,
        )

    def _record_success(self, candidate: tuple[str, str], response: ChatResponse) -> None:
        provider_name, model_id = candidate
        task_key = self._task_key or "default"
        self.global_store.set_active_model(task_key, provider_name, model_id)
        self.global_store.log_usage(
            provider=provider_name,
            model=model_id,
            mode=self.mode,
            task_key=task_key,
            prompt_tokens=response.prompt_tokens,
            completion_tokens=response.completion_tokens,
            cost_usd=response.cost_usd,
        )

    # -- dashboard -------------------------------------------------------------
    def dashboard_status(self) -> dict:
        catalog = self.global_store.load_catalog()
        active = (
            self.global_store.get_active_model(self._task_key)
            if self._task_key
            else None
        ) or self.global_store.latest_active_model()
        return {
            "mode": self.mode,
            "zero_cost_mode": self.zero_cost_mode,
            "paid_authorized": self.paid_authorized,
            "max_paid_cost_usd_per_task": self.max_paid_cost_usd_per_task,
            "active_provider": (active or {}).get("active_provider"),
            "active_model": (active or {}).get("active_model"),
            "total_cost_usd": self.global_store.total_cost_usd(),
            "free_models_count": len(filter_free_models(catalog)),
            "paid_models_count": len([e for e in catalog if not e.is_free]),
            "catalog_last_refreshed": self.global_store.catalog_last_refreshed(),
            "local_available": self.local_provider.is_available(),
            "cloud_configured": self.cloud_provider is not None,
            "recent_usage": self.global_store.recent_usage(limit=20),
        }
