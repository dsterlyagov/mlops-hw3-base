import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from empath.agent.factory import create_agent
from empath.config import AgentConfig, AppConfig
from empath.tools.example import calculate_sum


@pytest.mark.parametrize("a,b,expected", [(2, 3, 5), (-2, 2, 0), (0.5, 1.25, 1.75)])
def test_calculate_sum(a, b, expected):
    assert calculate_sum(a, b) == expected


@pytest.mark.parametrize("names", [["unknown"], ["calculate_sum", "calculate_sum"]])
def test_invalid_tools(names):
    with pytest.raises(ValidationError):
        AgentConfig(tools=names)


def test_enabled_tool(tmp_path, monkeypatch):
    prompt = tmp_path / "system.md"
    prompt.write_text("Test prompt")
    config = AppConfig.model_validate(
        {
            "model": {"provider": "openai", "name": "test", "api_key_env": "KEY"},
            "agent": {"system_prompt": str(prompt), "tools": ["calculate_sum"]},
        }
    )
    factory = Mock()
    monkeypatch.setitem(
        sys.modules, "deepagents", SimpleNamespace(create_deep_agent=factory)
    )
    monkeypatch.setattr("empath.agent.factory.create_model", lambda _: object())
    create_agent(config)
    assert factory.call_args.kwargs["tools"] == [calculate_sum]


def test_native_tool_schema():
    tools = pytest.importorskip("langchain_core.tools")
    native = tools.StructuredTool.from_function(calculate_sum)
    assert native.invoke({"a": 12, "b": 7}) == 19
    assert set(native.args) == {"a", "b"}


def test_native_agent_tool_cycle(monkeypatch, tmp_path):
    pytest.importorskip("deepagents")
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage, ToolMessage

    class ToolCallingModel(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    model = ToolCallingModel(responses=[
        AIMessage(content="", tool_calls=[{
            "name": "calculate_sum", "args": {"a": 12, "b": 7}, "id": "sum-1"
        }]),
        AIMessage(content="19"),
    ])
    prompt = tmp_path / "system.md"
    prompt.write_text("Use the calculation tool.")
    config = AppConfig.model_validate({
        "model": {"provider": "openai", "name": "test", "api_key_env": "KEY"},
        "agent": {"system_prompt": str(prompt), "tools": ["calculate_sum"]},
    })
    monkeypatch.setattr("empath.agent.factory.create_model", lambda _: model)
    result = create_agent(config).invoke({
        "messages": [{"role": "user", "content": "Add 12 and 7"}]
    })
    tool_messages = [
        message
        for message in result["messages"]
        if isinstance(message, ToolMessage)
        and message.tool_call_id == "sum-1"
    ]

    assert len(tool_messages) == 1
    assert tool_messages[0].name == "calculate_sum"
    assert float(tool_messages[0].content) == pytest.approx(19.0)
    assert isinstance(result["messages"][-1], AIMessage)
    assert result["messages"][-1].content == "19"
