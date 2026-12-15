"""Deterministic mock provider used in tests and CI.

No GPU, Ollama daemon, or network access is required. Responses are either
a fixed script (list of strings consumed in order) or produced by a
callable, so tests can simulate multi-step agent loops deterministically.
"""
from __future__ import annotations

from typing import Callable

from .base import ChatMessage, ChatResponse, ModelInfo


class MockProvider:
    def __init__(
        self,
        scripted_responses: list[str] | None = None,
        responder: Callable[[list[ChatMessage]], str] | None = None,
    ):
        self._script = list(scripted_responses or [])
        self._responder = responder
        self.calls: list[list[ChatMessage]] = []

    def is_available(self) -> bool:
        return True

    def list_models(self) -> list[ModelInfo]:
        return [ModelInfo(name="mock-model", size_bytes=0, quantization="n/a")]

    def chat(
        self,
        messages: list[ChatMessage],
        *,
        model: str = "mock-model",
        temperature: float = 0.2,
        num_ctx: int | None = None,
    ) -> ChatResponse:
        self.calls.append(messages)
        if self._responder is not None:
            content = self._responder(messages)
        elif self._script:
            content = self._script.pop(0)
        else:
            content = '{"action": "done", "message": "No more scripted responses."}'
        return ChatResponse(content=content, model=model, raw=None)
