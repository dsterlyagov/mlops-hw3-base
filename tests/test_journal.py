import asyncio
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from empath.api import create_app
from empath.journal import Journal
from empath.reliability import Budget, Limits, invoke_readonly
from empath.schemas import ChatRequest
from empath.security import Identity


@pytest.fixture
def recorded_client(monkeypatch, callback_stub):
    calls = []
    class Agent:
        async def ainvoke(self, payload, **kwargs):
            calls.append(payload)
            if payload == 'fail':
                raise RuntimeError('private')
            return {'messages': [SimpleNamespace(type='ai', content=payload)]}
        async def astream(self, payload, **kwargs):
            result = await self.ainvoke(payload, **kwargs)
            yield {'ns': (), 'type': 'values', 'data': result}
    monkeypatch.setattr('empath.api.load_config', lambda _: object())
    monkeypatch.setattr('empath.api.create_agent', lambda _: Agent())
    monkeypatch.setattr('empath.api.build_input', lambda _, p: p)
    monkeypatch.delenv('EMPATH_DATABASE_URL', raising=False)
    with TestClient(create_app()) as client:
        yield client, calls


def test_replay_and_payload_conflict(recorded_client):
    client, calls = recorded_client
    headers = {'Idempotency-Key': 'abc'}
    first = client.post('/chat', json={'prompt': 'hi'}, headers=headers)
    second = client.post('/chat', json={'prompt': 'hi'}, headers=headers)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() and calls == ['hi']
    assert client.post('/chat', json={'prompt': 'other'}, headers=headers).status_code == 409
    record = client.get('/requests/' + first.json()['request_id']).json()
    assert record['status'] == 'completed' and record['result'] == first.json()


def test_stream_replay_cross_transport(recorded_client):
    client, calls = recorded_client
    headers = {'Idempotency-Key': 'sse'}
    first = client.post('/chat/stream', json={'prompt': 'hi'}, headers=headers)
    replay = client.post('/chat/stream', json={'prompt': 'hi'}, headers=headers)
    assert first.status_code == replay.status_code == 200
    assert 'message.completed' in replay.text and 'message.delta' not in replay.text
    assert client.post('/chat', json={'prompt': 'hi'}, headers=headers).json()['text'] == 'hi'
    assert calls == ['hi']


def test_failed_not_reexecuted(recorded_client):
    client, calls = recorded_client
    headers = {'Idempotency-Key': 'failure'}
    first = client.post('/chat', json={'prompt': 'fail'}, headers=headers)
    assert first.status_code == 502 and 'private' not in first.text
    record = client.get('/requests/' + first.headers['X-Request-ID']).json()
    assert record['status'] == 'failed' and record['result'] is None
    assert client.post('/chat', json={'prompt': 'fail'}, headers=headers).status_code == 409
    assert calls == ['fail']


def test_scope_and_running_conflict():
    async def run():
        journal = Journal()
        a = Identity(user_id='a', tenant_id='x', role='user')
        b = Identity(user_id='b', tenant_id='x', role='user')
        body = ChatRequest(prompt='hi')
        row, fresh = await journal.claim(a, 'key', body)
        assert fresh
        with pytest.raises(HTTPException) as exc:
            await journal.claim(a, 'key', body)
        assert exc.value.status_code == 409
        with pytest.raises(HTTPException) as exc:
            await journal.get(b, row['request_id'])
        assert exc.value.status_code == 404
        assert (await journal.claim(b, 'key', body))[1]
        await journal.finish(row, 'cancelled', error='cancelled')
        assert (await journal.claim(a, 'key', body))[0]['status'] == 'cancelled'
    asyncio.run(run())


def test_invalid_key(recorded_client):
    client, calls = recorded_client
    assert client.post('/chat', json={'prompt':'hi'}, headers={'Idempotency-Key':'a b'}).status_code == 422
    assert not calls


def test_readonly_retry(callback_stub):
    class Transient(Exception):
        status_code = 503
    async def run():
        calls = []
        class Agent:
            async def ainvoke(self, *args, **kwargs):
                calls.append(1)
                if len(calls) == 1:
                    raise Transient()
                return 'ok'
        async def prepare():
            return Agent(), {}
        assert await invoke_readonly(Budget(Limits()), prepare, None, attempts=2) == 'ok'
        assert len(calls) == 2
        calls.clear()
        with pytest.raises(Transient):
            await invoke_readonly(Budget(Limits()), prepare, 'stateful', attempts=2)
        assert len(calls) == 1
    asyncio.run(run())


def test_postgres_reopen():
    dsn = os.getenv('EMPATH_TEST_DATABASE_URL')
    if not dsn:
        pytest.skip('EMPATH_TEST_DATABASE_URL not configured')
    pytest.importorskip('psycopg')
    async def run():
        first = Journal(dsn)
        await first.setup()
        identity = Identity(user_id=str(uuid4()), tenant_id='test', role='user')
        body = ChatRequest(prompt='hello')
        key = str(uuid4())
        row, fresh = await first.claim(identity, key, body)
        assert fresh
        await first.finish(row, 'completed', {'text':'hello'})
        second = Journal(dsn)
        same, fresh = await second.claim(identity, key, body)
        assert not fresh and same['request_id'] == row['request_id']
        assert same['result'] == {'text':'hello'}
        async with second.connection() as conn:
            await conn.execute('DELETE FROM empath_requests WHERE request_id=%s', (row['request_id'],))
    asyncio.run(run())


def test_stream_failure_never_replays_partial(recorded_client):
    client, calls = recorded_client
    headers = {'Idempotency-Key':'stream-failure'}
    response = client.post('/chat/stream', json={'prompt':'fail'}, headers=headers)
    assert 'request.failed' in response.text and 'message.completed' not in response.text
    import json
    rid = json.loads(response.text.splitlines()[1][6:])['request_id']
    assert client.get('/requests/' + rid).json()['status'] == 'failed'
    assert client.post('/chat/stream', json={'prompt':'fail'}, headers=headers).status_code == 409
    assert calls == ['fail']
