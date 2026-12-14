import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from empath.api import create_app, error_code, stream_events
from empath.reliability import Budget, BudgetExceeded, Limits, capacity


def test_callback_limits(callback_stub):
    budget = Budget(Limits(max_model_calls=1, max_tool_calls=2,
                          max_repeated_tool_calls=1))
    config = budget.options("thread")["config"]
    assert config["configurable"]["thread_id"] == "thread"
    handler = config["callbacks"][0]
    assert handler.raise_error
    handler.on_chat_model_start({}, [])
    handler.on_tool_start({"name": "sum"}, "1,2")
    with pytest.raises(BudgetExceeded):
        handler.on_tool_start({"name": "sum"}, "1,2")
    with pytest.raises(BudgetExceeded):
        handler.on_chat_model_start({}, [])
    assert budget.exceeded


def test_model_and_tool_counts():
    budget = Budget(Limits(max_model_calls=1))
    budget.count("model")
    with pytest.raises(BudgetExceeded):
        budget.count("model")
    budget = Budget(Limits(max_tool_calls=1))
    budget.count("tool", "one")
    with pytest.raises(BudgetExceeded):
        budget.count("tool", "two")


def test_input_output_limits():
    budget = Budget(Limits(max_input_chars=5))
    with pytest.raises(BudgetExceeded):
        budget.check_input("123456")
    budget = Budget(Limits(max_output_chars=5))
    budget.check_output(5)
    with pytest.raises(BudgetExceeded):
        budget.check_output(6)


def test_capacity_and_release():
    async def run():
        running = set()
        with pytest.raises(RuntimeError):
            async with capacity(running, 1, "a"):
                with pytest.raises(HTTPException) as exc:
                    async with capacity(running, 1, "b"):
                        pytest.fail("capacity exceeded")
                assert exc.value.status_code == 429
                raise RuntimeError
        assert not running
    asyncio.run(run())


def test_timeout():
    async def run():
        budget = Budget(Limits(timeout_seconds=0.01))
        with pytest.raises(TimeoutError):
            await budget.wait(lambda: asyncio.sleep(1))
    asyncio.run(run())


@pytest.mark.parametrize("status,code", [(429, "provider_rate_limit"),
                                         (503, "provider_unavailable"),
                                         (400, "agent_error")])
def test_provider_codes(status, code):
    assert error_code(SimpleNamespace(status_code=status)) == code


def test_http_timeout(monkeypatch, callback_stub):
    monkeypatch.setenv("EMPATH_LIMITS", '{"timeout_seconds":0.05}')
    class Slow:
        async def ainvoke(self, *args, **kwargs):
            await asyncio.sleep(5)
    monkeypatch.setattr("empath.api.load_config", lambda _: object())
    monkeypatch.setattr("empath.api.create_agent", lambda _: Slow())
    monkeypatch.setattr("empath.api.build_input", lambda _, p: {})
    with TestClient(create_app()) as client:
        response = client.post("/chat", json={"prompt": "hi"})
        assert response.status_code == 504
        assert response.json()["detail"] == "limit_reached"


def test_stream_deadline_and_close(callback_stub):
    closed = []
    class Slow:
        async def astream(self, *args, **kwargs):
            try:
                yield {"ns": (), "type": "messages", "data": (
                    SimpleNamespace(type="AIMessageChunk", content="partial"),
                    {"langgraph_node": "model"})}
                await asyncio.sleep(5)
            finally:
                closed.append(True)
    async def run():
        budget = Budget(Limits(timeout_seconds=0.05))
        return "".join([x async for x in stream_events(Slow(), {}, "r", budget=budget)])
    result = asyncio.run(run())
    assert "partial" in result and "limit_reached" in result
    assert "request.completed" not in result and closed == [True]


def test_sdk_callback_budget():
    pytest.importorskip("deepagents")
    from deepagents import create_deep_agent
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage

    class Model(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    def plus(a: int, b: int) -> int:
        """Add two numbers."""
        return a + b

    model = Model(responses=[AIMessage(content="", tool_calls=[{
        "name": "plus", "id": "call-1", "args": {"a": 1, "b": 2}}]),
        AIMessage(content="3")])
    agent = create_deep_agent(model=model, tools=[plus])
    budget = Budget(Limits(max_model_calls=1))
    with pytest.raises(Exception):
        agent.invoke({"messages": [{"role": "user", "content": "add"}]},
                     **budget.options(None))
    assert budget.exceeded
