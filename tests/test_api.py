import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from empath.api import create_app, stream_events


def message(content, kind="ai"):
    return SimpleNamespace(content=content, type=kind)


class FakeAgent:
    async def ainvoke(self, payload, **kwargs):
        return {"messages": [message(payload["prompt"])]}

    async def astream(self, payload, **kwargs):
        kwargs.pop("config", None)
        assert kwargs == {
            "stream_mode": ["messages", "values"], "subgraphs": True, "version": "v2"
        }
        for ns, kind, content, node in [
            (("child",), "AIMessageChunk", "child secret", "model"),
            ((), "tool", "tool secret", "tools"),
            ((), "AIMessageChunk", "hidden", "other"),
            ((), "AIMessageChunk", [{"type": "reasoning", "text": "secret"}], "model"),
            ((), "AIMessageChunk", "При", "model"),
            ((), "AIMessageChunk", "вет", "model"),
        ]:
            yield {"type": "messages", "ns": ns,
                   "data": (message(content, kind), {"langgraph_node": node})}
        yield {"type": "values", "ns": (), "data": {"messages": [message("Привет")]}}


@pytest.fixture
def client(monkeypatch, callback_stub):
    monkeypatch.setattr("empath.api.load_config", lambda path: object())
    monkeypatch.setattr("empath.api.create_agent", lambda config: FakeAgent())
    monkeypatch.setattr("empath.api.build_input", lambda config, prompt: {"prompt": prompt})
    with TestClient(create_app()) as client:
        yield client


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_chat(client):
    response = client.post("/chat", json={"prompt": "hello"})
    assert response.status_code == 200
    assert response.json()["text"] == "hello"
    assert response.json()["request_id"]


@pytest.mark.parametrize("body", [{}, {"prompt": "  "}, {"prompt": "a", "model": "x"}])
def test_invalid_request(client, body):
    assert client.post("/chat", json=body).status_code == 422
    assert client.post("/chat/stream", json=body).status_code == 422


def test_stream(client):
    response = client.post("/chat/stream", json={"prompt": "hello"})
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = [x.splitlines() for x in response.text.strip().split("\n\n")]
    assert [x[0] for x in frames] == [
        "event: request.started", "event: message.delta", "event: message.delta",
        "event: message.completed", "event: request.completed",
    ]
    data = [json.loads(x[1][6:]) for x in frames]
    assert len({x["request_id"] for x in data}) == 1
    assert data[1]["text"] + data[2]["text"] == data[3]["text"] == "Привет"
    assert "secret" not in response.text and "hidden" not in response.text


def test_setup_error(client, monkeypatch):
    def fail(_):
        raise RuntimeError("secret")
    monkeypatch.setattr("empath.api.create_agent", fail)
    response = client.post("/chat", json={"prompt": "hello"})
    assert response.status_code == 502 and "secret" not in response.text
    response = client.post("/chat/stream", json={"prompt": "hello"})
    assert "request.failed" in response.text and "secret" not in response.text


def test_stream_error():
    class Broken:
        async def astream(self, *args, **kwargs):
            yield {"type": "values", "ns": (), "data": {}}
            raise RuntimeError("secret")

    async def run():
        return "".join([x async for x in stream_events(Broken(), {}, "r")])

    result = asyncio.run(run())
    assert "request.failed" in result and "secret" not in result
    assert "request.completed" not in result


def test_stream_close():
    closed = []

    class Agent:
        async def astream(self, *args, **kwargs):
            try:
                yield {"type": "messages", "ns": (), "data": (
                    message("first", "AIMessageChunk"), {"langgraph_node": "model"})}
                await asyncio.sleep(60)
            finally:
                closed.append(True)

    async def run():
        stream = stream_events(Agent(), {}, "r")
        await anext(stream)
        assert "first" in await anext(stream)
        await stream.aclose()

    asyncio.run(run())
    assert closed == [True]
