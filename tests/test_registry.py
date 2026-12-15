import pytest

from agent.config import Settings, load_settings
from agent.providers.mock_provider import MockProvider
from agent.providers.ollama_provider import OllamaProvider
from agent.providers.registry import get_provider


def test_registry_returns_ollama_by_default():
    settings = load_settings(config_path="/nonexistent-config.yaml")
    provider = get_provider(settings)
    assert isinstance(provider, OllamaProvider)


def test_registry_returns_mock_when_configured():
    settings = Settings()
    settings.raw["provider"] = "mock"
    provider = get_provider(settings)
    assert isinstance(provider, MockProvider)


def test_registry_rejects_unknown_remote_provider_without_opt_in():
    settings = Settings()
    settings.raw["provider"] = "some-remote-api"
    with pytest.raises(ValueError):
        get_provider(settings)
