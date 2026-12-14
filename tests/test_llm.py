import sys
from types import ModuleType
from unittest.mock import Mock

import pytest

from empath.config import ConfigError, ModelConfig
from empath.llm.factory import create_model


@pytest.mark.parametrize("provider", ["openai", "openai_compatible"])
def test_provider_selection(monkeypatch, provider):
    monkeypatch.setenv("TEST_KEY", "dummy")
    constructor = Mock()
    if provider == "openai":
        module = ModuleType("langchain.chat_models")
        module.init_chat_model = constructor
        monkeypatch.setitem(sys.modules, "langchain.chat_models", module)
        extra = {}
    else:
        module = ModuleType("langchain_openai")
        module.ChatOpenAI = constructor
        monkeypatch.setitem(sys.modules, "langchain_openai", module)
        extra = {"base_url": "http://localhost:8000/v1"}
    config = ModelConfig(provider=provider, name="model", api_key_env="TEST_KEY", **extra)
    assert create_model(config) is constructor.return_value
    assert constructor.call_args.kwargs["model"] == "model"
    assert constructor.call_args.kwargs["api_key"] == "dummy"
    assert constructor.call_args.kwargs["max_retries"] == 0
    if extra:
        assert constructor.call_args.kwargs["base_url"] == extra["base_url"]
    else:
        assert constructor.call_args.kwargs["model_provider"] == "openai"


def test_missing_key(monkeypatch):
    monkeypatch.delenv("TEST_KEY", raising=False)
    config = ModelConfig(provider="openai", name="model", api_key_env="TEST_KEY")
    with pytest.raises(ConfigError, match="TEST_KEY"):
        create_model(config)
