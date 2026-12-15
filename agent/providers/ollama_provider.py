"""Local Ollama provider — the default, always-available inference backend.

Talks to a local Ollama daemon over HTTP (default http://127.0.0.1:11434).
No external network access is required once models are pulled locally.
"""
from __future__ import annotations

import json
from urllib import error as urlerror
from urllib import request as urlrequest

from .base import ChatMessage, ChatResponse, ModelInfo, ProviderError


class OllamaProvider:
    def __init__(self, host: str = "http://127.0.0.1:11434", timeout_seconds: int = 300):
        self.host = host.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _post(self, path: str, payload: dict) -> dict:
        url = f"{self.host}{path}"
        data = json.dumps(payload).encode("utf-8")
        req = urlrequest.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urlrequest.urlopen(req, timeout=self.timeout_seconds) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urlerror.URLError as exc:
            raise ProviderError(
                f"Could not reach local Ollama daemon at {self.host}: {exc}"
            ) from exc

    def _get(self, path: str) -> dict:
        url = f"{self.host}{path}"
        try:
            with urlrequest.urlopen(url, timeout=self.timeout_seconds) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urlerror.URLError as exc:
            raise ProviderError(
                f"Could not reach local Ollama daemon at {self.host}: {exc}"
            ) from exc

    def is_available(self) -> bool:
        try:
            self._get("/api/tags")
            return True
        except ProviderError:
            return False

    def list_models(self) -> list[ModelInfo]:
        data = self._get("/api/tags")
        models = []
        for m in data.get("models", []):
            models.append(
                ModelInfo(
                    name=m.get("name", "unknown"),
                    size_bytes=m.get("size"),
                    quantization=(m.get("details") or {}).get("quantization_level"),
                )
            )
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
            "stream": False,
            "options": {"temperature": temperature},
        }
        if num_ctx:
            payload["options"]["num_ctx"] = num_ctx
        data = self._post("/api/chat", payload)
        content = (data.get("message") or {}).get("content", "")
        return ChatResponse(content=content, model=model, raw=data)
