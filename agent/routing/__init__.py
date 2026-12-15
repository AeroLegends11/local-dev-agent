"""Optional intelligent AI routing proxy.

This package extends the existing provider architecture — it does **not**
duplicate the agent engine. ``RoutingProvider`` (see ``router_provider.py``)
implements the same ``agent.providers.base.ModelProvider`` interface as
``OllamaProvider``/``MockProvider``, so the planner/executor/core agent
loop is completely unaware that routing is happening; it just calls
``provider.chat(...)`` like always.

Local inference stays the default for the whole application. Nothing in
this package is imported or executed unless a user explicitly sets
``provider: routing`` in ``config.yaml``.
"""
