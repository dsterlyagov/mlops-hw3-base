import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from empath.agent.factory import build_input, create_agent
from empath.config import AppConfig, ConfigError
from empath.tools.example import calculate_sum


def config(**overrides):
    child = {
        "name": "calculation-assistant",
        "description": "Perform arithmetic",
        "tools": ["calculate_sum"],
        "skills": ["calculation"],
        **overrides,
    }
    return AppConfig.model_validate({
        "model": {"provider": "openai", "name": "parent", "api_key_env": "KEY"},
        "agent": {"subagents": [child]},
    })


def mock_factory(monkeypatch):
    factory = Mock()
    monkeypatch.setitem(sys.modules, "deepagents", SimpleNamespace(create_deep_agent=factory))
    return factory


def test_inheritance_and_explicit_tools(monkeypatch):
    factory = mock_factory(monkeypatch)
    model = Mock(return_value=object())
    monkeypatch.setattr("empath.agent.factory.create_model", model)
    create_agent(config())
    child = factory.call_args.kwargs["subagents"][0]
    assert child["name"] == "calculation-assistant"
    assert child["tools"] == [calculate_sum]
    assert child["skills"] == ["/skills/"]
    assert "model" not in child
    assert factory.call_args.kwargs["tools"] == []
    assert factory.call_args.kwargs["skills"] == []
    model.assert_called_once()


def test_override_model(monkeypatch):
    factory = mock_factory(monkeypatch)
    monkeypatch.setattr("empath.agent.factory.create_model", lambda cfg: cfg.name)
    cfg = config(model={"provider": "openai_compatible", "name": "child",
                        "base_url": "http://localhost:8000/v1", "api_key_env": "LOCAL"})
    create_agent(cfg)
    assert factory.call_args.kwargs["model"] == "parent"
    assert factory.call_args.kwargs["subagents"][0]["model"] == "child"


def test_seed_child_only(monkeypatch):
    encode = Mock(return_value={"content": "encoded"})
    monkeypatch.setitem(sys.modules, "deepagents.backends.utils", SimpleNamespace(create_file_data=encode))
    assert set(build_input(config(), "add")["files"]) == {"/skills/calculation/SKILL.md"}
    encode.assert_called_once()


@pytest.mark.parametrize("overrides", [
    {"name": "general-purpose"}, {"name": "../bad"}, {"description": " "},
    {"tools": []}, {"skills": ["bad"]}, {"subagents": []},
])
def test_invalid_child(overrides):
    with pytest.raises(ValidationError):
        config(**overrides)


def test_duplicate_child():
    data = config().model_dump()
    data["agent"]["subagents"] *= 2
    with pytest.raises(ValidationError):
        AppConfig.model_validate(data)


def test_missing_child_prompt(monkeypatch, tmp_path):
    factory = mock_factory(monkeypatch)
    with pytest.raises(ConfigError):
        create_agent(config(system_prompt=str(tmp_path / "missing.md")))
    factory.assert_not_called()


def test_native_delegation(monkeypatch):
    pytest.importorskip("deepagents")
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage, ToolMessage

    class ToolCallingModel(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    parent = ToolCallingModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "task", "id": "delegate-1",
            "args": {"description": "Add 12 and 7", "subagent_type": "calculation-assistant"}}]),
        AIMessage(content="CALC: 19"),
    ])
    child = ToolCallingModel(responses=[
        AIMessage(content="", tool_calls=[{"name": "calculate_sum", "id": "sum-1",
            "args": {"a": 12, "b": 7}}]),
        AIMessage(content="CALC: 19"),
    ])
    cfg = config(skills=[], model={"provider": "openai", "name": "child", "api_key_env": "KEY"})
    monkeypatch.setattr("empath.agent.factory.create_model", lambda c: parent if c.name == "parent" else child)
    result = create_agent(cfg).invoke(build_input(cfg, "Delegate arithmetic"))
    assert any(isinstance(m, ToolMessage) and m.tool_call_id == "delegate-1"
               and "CALC: 19" in str(m.content) for m in result["messages"])
    assert result["messages"][-1].content == "CALC: 19"
