"""Optional remote provider: OpenRouter (https://openrouter.ai).

This provider is only ever constructed/used if the user explicitly opts
into the AI routing proxy (``provider: routing`` in config.yaml) *and*
selects an operating mode other than Private. It is never used by
default and the app remains fully functional with this module unused and
no network access available.

Authentication: reads the API key from an environment variable only
(never from a committed config file), so no secret ever needs to live in
this repository or in ``config.yaml``.
"""
from __future__ import annotations

import json
import os
from urllib import error as urlerror
from urllib import request as urlrequest

from .base import (
    ChatMessage,
    ChatResponse,
    ModelInfo,
    ModelUnavailableError,
    ProviderError,
    RateLimitedError,
)

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_API_KEY_ENV = "OPENROUTER_API_KEY"


class OpenRouterProvider:
    """Talks to OpenRouter's OpenAI-compatible API.

    Network I/O is isolated behind ``_get``/``_post`` so tests can
    monkeypatch them instead of making real HTTP calls.
    """

    name = "openrouter"

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        api_key_env: str = DEFAULT_API_KEY_ENV,
        timeout_seconds: int = 120,
        app_title: str = "local-dev-agent",
        app_url: str = "https://github.com/AeroLegends11/local-dev-agent",
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env
        self.timeout_seconds = timeout_seconds
        self.app_title = app_title
        self.app_url = app_url

    @property
    def api_key(self) -> str | None:
        return os.environ.get(self.api_key_env)

    def _headers(self) -> dict:
        key = self.api_key
        headers = {
            "Content-Type": "application/json",
            # OpenRouter asks integrations to identify themselves; this is
            # a courtesy header, not a tracking mechanism we control.
            "HTTP-Referer": self.app_url,
            "X-Title": self.app_title,
        }
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _get(self, path: str) -> dict:
        req = urlrequest.Request(f"{self.base_url}{path}", headers=self._headers())
        try:
            with urlrequest.urlopen(req, timeout=self.timeout_seconds) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urlerror.HTTPError as exc:
            self._raise_for_http_error(exc)
        except urlerror.URLError as exc:
            raise ProviderError(f"Could not reach OpenRouter: {exc}") from exc

    def _post(self, path: str, payload: dict) -> dict:
        data = json.dumps(payload).encode("utf-8")
        req = urlrequest.Request(
            f"{self.base_url}{path}", data=data, headers=self._headers(), method="POST"
        )
        try:
            with urlrequest.urlopen(req, timeout=self.timeout_seconds) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urlerror.HTTPError as exc:
            self._raise_for_http_error(exc)
        except urlerror.URLError as exc:
            raise ProviderError(f"Could not reach OpenRouter: {exc}") from exc

    def _raise_for_http_error(self, exc: urlerror.HTTPError):
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        if exc.code == 429:
            raise RateLimitedError(f"OpenRouter rate-limited the request: {body}") from exc
        if exc.code in (402, 403):
            raise ProviderError(
                f"OpenRouter rejected the request (HTTP {exc.code}), likely a "
                f"billing/authorization issue: {body}"
            ) from exc
        if exc.code == 404:
            raise ModelUnavailableError(f"OpenRouter model not found: {body}") from exc
        raise ProviderError(f"OpenRouter HTTP {exc.code}: {body}") from exc

    def is_available(self) -> bool:
        try:
            self.fetch_catalog()
            return True
        except ProviderError:
            return False

    def fetch_catalog(self) -> list[dict]:
        """Return the raw list of model entries from GET /models.

        This endpoint is public (no API key required) and is used both for
        the "list installed models" UI and for free-model discovery.
        """
        data = self._get("/models")
        return data.get("data", [])

    def list_models(self) -> list[ModelInfo]:
        models = []
        for entry in self.fetch_catalog():
            models.append(ModelInfo(name=entry.get("id", "unknown")))
        return models

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str,
        temperature: float = 0.2,
        num_ctx: int | None = None,
    ) -> ChatResponse:
        payload = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        if num_ctx:
            payload["max_tokens"] = min(num_ctx, 4096)
        data = self._post("/chat/completions", payload)
        choice = (data.get("choices") or [{}])[0]
        content = ((choice.get("message") or {}).get("content")) or ""
        usage = data.get("usage") or {}
        return ChatResponse(
            content=content,
            model=model,
            raw=data,
            provider=self.name,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            cost_usd=0.0,  # filled in by the router from catalog pricing + usage
        )
