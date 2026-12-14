import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from empath.agent.factory import build_input, create_agent
from empath.config import AgentConfig, AppConfig, ConfigError


def config(enabled=True):
    return AppConfig.model_validate({
        "model": {"provider": "openai", "name": "test", "api_key_env": "KEY"},
        "agent": {
            "tools": ["calculate_sum"],
            "skills": ["calculation"] if enabled else [],
        },
    })


def test_disabled_skill():
    assert build_input(config(False), "hi") == {
        "messages": [{"role": "user", "content": "hi"}]
    }


@pytest.mark.parametrize("skills", [["unknown"], ["../secret"], ["calculation"] * 2])
def test_invalid_skills(skills):
    with pytest.raises(ValidationError):
        AgentConfig(tools=["calculate_sum"], skills=skills)


def test_requires_tool():
    with pytest.raises(ValidationError):
        AgentConfig(skills=["calculation"])


def test_skill_source(monkeypatch):
    factory = Mock()
    monkeypatch.setitem(sys.modules, "deepagents", SimpleNamespace(create_deep_agent=factory))
    monkeypatch.setattr("empath.agent.factory.create_model", lambda _: object())
    create_agent(config())
    assert factory.call_args.kwargs["skills"] == ["/skills/"]


def test_seed_only_selected_file(monkeypatch):
    encode = Mock(return_value={"content": "encoded"})
    monkeypatch.setitem(sys.modules, "deepagents.backends.utils", SimpleNamespace(create_file_data=encode))
    payload = build_input(config(), "add")
    assert set(payload["files"]) == {"/skills/calculation/SKILL.md"}
    assert "CALC:" in encode.call_args.args[0]
    assert payload["messages"][0]["content"] == "add"


@pytest.mark.parametrize("content", [None, "  "])
def test_invalid_skill_file(tmp_path, monkeypatch, content):
    monkeypatch.setattr("empath.agent.factory.ROOT", tmp_path)
    monkeypatch.setitem(sys.modules, "deepagents.backends.utils", SimpleNamespace(create_file_data=Mock()))
    if content is not None:
        path = tmp_path / "skills/calculation/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(content)
    with pytest.raises(ConfigError):
        build_input(config(), "add")


def test_native_skill_and_tool_cycle(monkeypatch):
    pytest.importorskip("deepagents")
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

    seen = []

    class ToolCallingModel(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, messages, *args, **kwargs):
            seen.append(list(messages))
            return super()._generate(messages, *args, **kwargs)

    model = ToolCallingModel(responses=[
        AIMessage(content="", tool_calls=[{
            "name": "read_file", "args": {"file_path": "/skills/calculation/SKILL.md"},
            "id": "read-1",
        }]),
        AIMessage(content="", tool_calls=[{
            "name": "calculate_sum", "args": {"a": 12, "b": 7}, "id": "sum-1",
        }]),
        AIMessage(content="CALC: 19"),
    ])
    monkeypatch.setattr("empath.agent.factory.create_model", lambda _: model)
    cfg = config()
    result = create_agent(cfg).invoke(build_input(cfg, "Add 12 and 7"))
    initial = "\n".join(str(m.content) for m in seen[0] if isinstance(m, SystemMessage))
    assert "calculation" in initial
    assert "CALC:" not in initial
    outputs = {m.tool_call_id: str(m.content) for m in result["messages"] if isinstance(m, ToolMessage)}
    assert "CALC:" in outputs["read-1"]
    assert outputs["sum-1"] in {"19", "19.0"}
    assert result["messages"][-1].content == "CALC: 19"
