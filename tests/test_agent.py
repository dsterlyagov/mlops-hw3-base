import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from empath.agent.factory import create_agent
from empath.config import AppConfig, ConfigError


def config(prompt):
    return AppConfig.model_validate(
        {
            "model": {"provider": "openai", "name": "test", "api_key_env": "KEY"},
            "agent": {"system_prompt": str(prompt)},
        }
    )


def test_factory(tmp_path, monkeypatch):
    prompt = tmp_path / "system.md"
    prompt.write_text("You are Empath.")
    model = object()
    factory = Mock()
    monkeypatch.setitem(
        sys.modules, "deepagents", SimpleNamespace(create_deep_agent=factory)
    )
    monkeypatch.setattr("empath.agent.factory.create_model", lambda _: model)
    assert create_agent(config(prompt)) is factory.return_value
    factory.assert_called_once_with(
        model=model, system_prompt="You are Empath.", tools=[], skills=[], subagents=[]
    )


@pytest.mark.parametrize("content", [None, "  "])
def test_invalid_prompt(tmp_path, monkeypatch, content):
    prompt = tmp_path / "system.md"
    if content is not None:
        prompt.write_text(content)
    factory = Mock()
    monkeypatch.setitem(
        sys.modules, "deepagents", SimpleNamespace(create_deep_agent=factory)
    )
    with pytest.raises(ConfigError):
        create_agent(config(prompt))
    factory.assert_not_called()
