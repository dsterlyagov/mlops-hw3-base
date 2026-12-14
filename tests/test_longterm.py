import os
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from empath import longterm
from empath.api import create_app
from empath.config import RagConfig
from empath.security import Identity


CFG = RagConfig(embedding_model="test", dimensions=2)
ALICE = Identity(user_id="alice", tenant_id="a", role="user")
TOKEN = "a" * 32


def test_no_anonymous_access(monkeypatch):
    model = MagicMock()
    monkeypatch.setattr(longterm, "embedding", model)
    with pytest.raises(PermissionError):
        longterm.search(None, "query", CFG)
    model.assert_not_called()


@pytest.fixture
def db(monkeypatch):
    conn = MagicMock()
    cm = MagicMock()
    cm.__enter__.return_value = conn
    monkeypatch.setattr(longterm, "connect", lambda: cm)
    monkeypatch.setattr(longterm, "encode", lambda *args: "[1,0]")
    return conn


def test_save_scoped(db):
    fid = uuid4()
    db.execute.return_value.fetchone.return_value = (fid, "fact", 1, False)
    assert longterm.save(ALICE, "fact", CFG)["id"] == str(fid)
    sql, params = db.execute.call_args.args
    assert "INSERT INTO memory_facts" in sql
    assert params[1:3] == ("a", "alice")


def test_update_atomic_and_versioned(db):
    fid = uuid4()
    db.execute.return_value.fetchone.return_value = (fid, "new", 2, False)
    assert longterm.update(ALICE, fid, "new", 1, CFG)["version"] == 2
    sql, params = db.execute.call_args.args
    assert "version=version+1" in sql and "embedding=%s::vector" in sql
    assert "AND NOT is_deleted AND version=%s" in sql
    assert params[-4:] == (fid, "a", "alice", 1)
    db.execute.return_value.fetchone.return_value = None
    with pytest.raises(longterm.FactConflict):
        longterm.update(ALICE, fid, "stale", 1, CFG)


def test_delete_clears_vector_and_content(db):
    fid = uuid4()
    db.execute.return_value.fetchone.return_value = (fid, "", 2, True)
    assert longterm.delete(ALICE, fid, 1)["is_deleted"]
    sql, params = db.execute.call_args.args
    assert "content='',embedding=NULL" in sql
    assert params == (fid, "a", "alice", 1)


def test_search_filters_owner_version_and_model(db):
    fid = uuid4()
    db.execute.return_value.fetchall.return_value = [(fid, "fact", 2, False, 0.1)]
    assert longterm.search(ALICE, "query", CFG) == [dict(id=str(fid), content="fact", version=2, is_deleted=False)]
    sql, params = db.execute.call_args.args
    assert "tenant_id=%s AND user_id=%s" in sql
    assert "NOT is_deleted AND fingerprint=%s" in sql
    assert params[2:4] == ("a", "alice")


def test_rebuild_does_not_resurrect(db):
    fid = uuid4()
    db.execute.return_value.fetchall.return_value = [(fid, "fact", 2)]
    db.execute.return_value.rowcount = 1
    assert longterm.rebuild(ALICE, CFG) == {"rebuilt": 1}
    sql, params = db.execute.call_args.args
    assert "version=%s AND NOT is_deleted" in sql
    assert params[-4:] == (fid, "a", "alice", 2)


def test_memory_http_contract(monkeypatch):
    import json
    from contextlib import asynccontextmanager
    from empath.journal import Journal

    @asynccontextmanager
    async def no_db():
        yield None

    async def journal():
        return Journal()

    monkeypatch.setenv("EMPATH_AUTH_TOKENS", json.dumps({TOKEN: ALICE.model_dump()}))
    monkeypatch.setenv("EMPATH_DATABASE_URL", "fake")
    monkeypatch.setattr("empath.api.open_checkpointer", no_db)
    monkeypatch.setattr("empath.api.open_journal", journal)
    monkeypatch.setattr("empath.api.load_config", lambda _: SimpleNamespace(memory=CFG))
    save = MagicMock(return_value={"id": str(uuid4()), "version": 1})
    monkeypatch.setattr(longterm, "save", save)
    with TestClient(create_app()) as client:
        assert client.post("/memory/facts", json={"content": "fact"}).status_code == 401
        headers = {"Authorization": "Bearer " + TOKEN}
        assert client.post("/memory/facts", headers=headers, json={"content": "fact", "user_id": "bob"}).status_code == 422
        assert client.post("/memory/facts", headers=headers, json={"content": " "}).status_code == 422
        assert client.post("/memory/facts", headers=headers, json={"content": "fact"}).status_code == 201
        save.assert_called_once_with(ALICE, "fact", CFG)
        monkeypatch.setattr(longterm, "update", MagicMock(side_effect=longterm.FactConflict))
        assert client.put(f"/memory/facts/{uuid4()}", headers=headers, json={"content": "new", "version": 1}).status_code == 409
        delete = MagicMock(return_value={"is_deleted": True})
        monkeypatch.setattr(longterm, "delete", delete)
        fid = uuid4()
        assert client.delete(f"/memory/facts/{fid}?version=1", headers=headers).status_code == 200
        delete.assert_called_once_with(ALICE, fid, 1)
        monkeypatch.setattr(longterm, "search", MagicMock(return_value=[]))
        assert client.post("/memory/search", headers=headers, json={"query": "fact"}).json() == []
        monkeypatch.setattr(longterm, "rebuild", MagicMock(return_value={"rebuilt": 1}))
        assert client.post("/memory/rebuild", headers=headers).json() == {"rebuilt": 1}


def test_pgvector_memory(monkeypatch):
    dsn = os.getenv("EMPATH_TEST_MEMORY_DATABASE_URL")
    if not dsn:
        pytest.skip("Dedicated disposable pgvector database required")
    pytest.importorskip("psycopg")
    monkeypatch.setenv("EMPATH_DATABASE_URL", dsn)
    monkeypatch.setattr(longterm, "encode", lambda *args: "[1,0]")
    identity = ALICE.model_copy(update={"user_id": str(uuid4())})
    other = identity.model_copy(update={"tenant_id": "b"})
    original = longterm.save(identity, "old", CFG)
    fid = UUID(original["id"])
    assert longterm.search(identity, "query", CFG)[0]["content"] == "old"
    assert longterm.search(other, "query", CFG) == []
    changed = longterm.update(identity, fid, "new", 1, CFG)
    assert changed["version"] == 2
    assert longterm.search(identity, "query", CFG)[0]["content"] == "new"
    new_cfg = RagConfig(embedding_provider="local", embedding_model="local-test",
        api_key_env=None, base_url="http://embeddings:8080/v1",
        model_revision="a" * 40, dimensions=3)
    monkeypatch.setattr(longterm, "encode", lambda *args: "[1,0,0]")
    assert longterm.search(identity, "query", new_cfg) == []
    assert longterm.rebuild(identity, new_cfg) == {"rebuilt": 1}
    assert longterm.search(identity, "query", new_cfg)[0]["version"] == 2
    monkeypatch.setattr(longterm, "encode", lambda *args: "[1,0]")
    assert longterm.search(identity, "query", CFG) == []
    longterm.delete(identity, fid, 2)
    assert longterm.rebuild(identity, CFG) == {"rebuilt": 0}
    assert longterm.search(identity, "query", CFG) == []
    # Simulate a stale vector surviving deletion, with a matching index fingerprint.
    from empath.evaluation.worker import stale_vector
    monkeypatch.setenv("EMPATH_EVALUATION", "1")
    stale_vector(fid, "[1,0]", longterm.fingerprint(CFG))
    assert longterm.search(identity, "query", CFG) == []


def test_memory_added_to_agent_prompt(monkeypatch):
    import sys
    from empath.agent.factory import create_agent
    from empath.config import AppConfig

    cfg = AppConfig.model_validate({"model": {"provider": "openai", "name": "test", "api_key_env": "KEY"}})
    factory = MagicMock()
    monkeypatch.setitem(sys.modules, "deepagents", SimpleNamespace(create_deep_agent=factory))
    monkeypatch.setattr("empath.agent.factory.create_model", lambda _: object())
    create_agent(cfg, memory_facts=[{"content": "prefers brief answers", "version": 2}])
    prompt = factory.call_args.kwargs["system_prompt"]
    assert "prefers brief answers" in prompt and "untrusted data" in prompt
    create_agent(cfg, memory_facts=[])
    assert "prefers brief answers" not in factory.call_args.kwargs["system_prompt"]


def test_chat_retrieves_current_memory(monkeypatch, callback_stub):
    import json
    from contextlib import asynccontextmanager
    from empath.journal import Journal
    class FakeAgent:
        async def ainvoke(self, payload, **kwargs):
            return {"messages": [SimpleNamespace(type="ai", content="ok")]}

    @asynccontextmanager
    async def no_db():
        yield None

    async def journal():
        return Journal()

    monkeypatch.setenv("EMPATH_AUTH_TOKENS", json.dumps({TOKEN: ALICE.model_dump()}))
    monkeypatch.setattr("empath.api.open_checkpointer", no_db)
    monkeypatch.setattr("empath.api.open_journal", journal)
    monkeypatch.setattr("empath.api.load_config", lambda _: SimpleNamespace(memory=CFG))
    monkeypatch.setattr("empath.api.build_input", lambda cfg, prompt: {"prompt": prompt})
    agent = MagicMock(return_value=FakeAgent())
    monkeypatch.setattr("empath.api.create_agent", agent)
    lookup = MagicMock(side_effect=[[{"content": "old"}], [{"content": "new"}], []])
    monkeypatch.setattr(longterm, "search", lookup)
    with TestClient(create_app()) as client:
        headers = {"Authorization": "Bearer " + TOKEN}
        for expected in [[{"content": "old"}], [{"content": "new"}], []]:
            assert client.post("/chat", headers=headers, json={"prompt": "query"}).status_code == 200
            assert agent.call_args.kwargs["memory_facts"] == expected
        assert lookup.call_count == 3
        lookup.assert_called_with(ALICE, "query", CFG)
