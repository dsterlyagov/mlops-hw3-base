import asyncio
import json
import os
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from empath.api import create_app
from empath.memory import conversation_guard, graph_options


def test_disabled(monkeypatch):
    monkeypatch.delenv("EMPATH_DATABASE_URL", raising=False)
    with TestClient(create_app()) as client:
        for path in ("/chat", "/chat/stream"):
            assert client.post(path, json={"prompt": "hi", "conversation_id": str(uuid4())}).status_code == 503
        assert client.post("/chat", json={"prompt": "hi", "conversation_id": "bad"}).status_code == 422


def test_guard():
    async def run():
        active = set()
        async with conversation_guard(active, "a"):
            with pytest.raises(HTTPException) as exc:
                async with conversation_guard(active, "a"):
                    pytest.fail("overlap")
            assert exc.value.status_code == 409
            async with conversation_guard(active, "b"):
                assert active == {"a", "b"}
        assert not active
        with pytest.raises(RuntimeError):
            async with conversation_guard(active, "a"):
                raise RuntimeError
        assert not active
    asyncio.run(run())


def test_conversations(monkeypatch, callback_stub):
    # In-process fake saver: verifies HTTP wiring, not actual database persistence.
    saver = {}

    @asynccontextmanager
    async def open_fake():
        yield saver

    class Agent:
        async def ainvoke(self, payload, *, config):
            thread = config["configurable"]["thread_id"]
            values = saver.setdefault(thread, [])
            values.append(payload["prompt"])
            return {"messages": [SimpleNamespace(type="ai", content="|".join(values))]}

        async def astream(self, payload, **kwargs):
            state = await self.ainvoke(payload, config=kwargs["config"])
            yield {"ns": (), "type": "values", "data": state}

    def factory(config, *, checkpointer):
        assert checkpointer is saver
        return Agent()

    monkeypatch.setattr("empath.api.open_checkpointer", open_fake)
    monkeypatch.setattr("empath.api.load_config", lambda _: object())
    monkeypatch.setattr("empath.api.create_agent", factory)
    monkeypatch.setattr("empath.api.build_input", lambda _, prompt: {"prompt": prompt})
    with TestClient(create_app()) as client:
        first = client.post("/chat", json={"prompt": "one"}).json()
        cid = first["conversation_id"]
        assert first["text"] == "one"
        second = client.post("/chat", json={"prompt": "two", "conversation_id": cid}).json()
        assert second["text"] == "one|two"
        other = client.post("/chat", json={"prompt": "other"}).json()
        assert other["text"] == "other" and other["conversation_id"] != cid
        stream = client.post("/chat/stream", json={"prompt": "three", "conversation_id": cid})
        frames = [json.loads(x[1][6:]) for x in (f.splitlines() for f in stream.text.strip().split("\n\n"))]
        assert frames[0]["conversation_id"] == cid
        assert frames[1]["text"] == "one|two|three"
    with TestClient(create_app()) as client:
        result = client.post("/chat", json={"prompt": "four", "conversation_id": cid}).json()
        assert result["text"] == "one|two|three|four"


def test_postgres_checkpoint_restart():
    dsn = os.getenv("EMPATH_TEST_DATABASE_URL")
    if not dsn:
        pytest.skip("EMPATH_TEST_DATABASE_URL not configured")
    pytest.importorskip("langgraph.checkpoint.postgres.aio")
    from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
    from langgraph.graph import START, StateGraph
    from typing import TypedDict, Annotated
    from operator import add

    class State(TypedDict):
        values: Annotated[list[str], add]

    def graph(saver):
        builder = StateGraph(State)
        builder.add_node("noop", lambda state: {"values": []})
        builder.add_edge(START, "noop")
        return builder.compile(checkpointer=saver)

    async def run():
        one, two = uuid4(), uuid4()
        async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
            await saver.setup()
            assert (await graph(saver).ainvoke({"values": ["a"]}, **graph_options(one)))["values"] == ["a"]
        async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
            try:
                assert (await graph(saver).ainvoke({"values": ["b"]}, **graph_options(one)))["values"] == ["a", "b"]
                assert (await graph(saver).ainvoke({"values": ["c"]}, **graph_options(two)))["values"] == ["c"]
            finally:
                await saver.adelete_thread(str(one))
                await saver.adelete_thread(str(two))
    asyncio.run(run())
