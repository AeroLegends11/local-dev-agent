import pytest

from agent.providers.base import ChatMessage
from agent.providers.mock_provider import MockProvider


def test_mock_provider_scripted_responses():
    provider = MockProvider(scripted_responses=["hello", "world"])
    r1 = provider.chat([ChatMessage(role="user", content="hi")], model="mock")
    r2 = provider.chat([ChatMessage(role="user", content="hi again")], model="mock")
    assert r1.content == "hello"
    assert r2.content == "world"
    assert len(provider.calls) == 2


def test_mock_provider_responder_callable():
    def responder(messages):
        return f"echo:{messages[-1].content}"

    provider = MockProvider(responder=responder)
    r = provider.chat([ChatMessage(role="user", content="ping")], model="mock")
    assert r.content == "echo:ping"


def test_mock_provider_is_available_and_lists_models():
    provider = MockProvider()
    assert provider.is_available() is True
    models = provider.list_models()
    assert len(models) == 1
    assert models[0].name == "mock-model"
