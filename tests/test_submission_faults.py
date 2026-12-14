"""Controlled contract failures: never connect to a real model or external service."""
import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from empath.api import create_app
from empath.apps.nimbusdesk import tools
from empath.config import RagConfig
from empath.rag import make_search_tool
from empath.security import Identity


@pytest.mark.parametrize('status,code',[(429,'provider_rate_limit'),(503,'provider_unavailable')])
@pytest.mark.parametrize('path',['/chat','/chat/stream'])
def test_controlled_model_failure_is_terminal(monkeypatch, callback_stub, status, code, path):
    calls=[]
    class ProviderFailure(Exception):
        status_code=status
    class Model:
        async def ainvoke(self,*args,**kwargs):
            calls.append(1)
            raise ProviderFailure('synthetic provider detail')
        async def astream(self,*args,**kwargs):
            calls.append(1)
            raise ProviderFailure('synthetic provider detail')
            yield None
    monkeypatch.delenv('EMPATH_DATABASE_URL',raising=False)
    monkeypatch.setenv('EMPATH_LIMITS','{"max_readonly_attempts":1}')
    monkeypatch.setattr('empath.api.load_config',lambda _:object())
    monkeypatch.setattr('empath.api.create_agent',lambda _:Model())
    monkeypatch.setattr('empath.api.build_input',lambda _,p:{})
    with TestClient(create_app()) as client:
        response=client.post(path,json={'prompt':'test'},headers={'Idempotency-Key':'failure'})
        if path=='/chat':
            assert response.status_code==status
            assert response.json()['detail']==code
            rid=response.headers['X-Request-ID']
        else:
            assert response.status_code==200
            assert 'request.failed' in response.text and code in response.text
            assert 'request.completed' not in response.text
            rid=json.loads(response.text.splitlines()[1][6:])['request_id']
        assert 'synthetic provider detail' not in response.text
        assert client.get('/requests/'+rid).json()['status']=='failed'
        assert client.post(path,json={'prompt':'test'},headers={'Idempotency-Key':'failure'}).status_code==409
    assert calls==[1]


@pytest.mark.parametrize('failure',['connect','503'])
def test_http_tool_failure_controlled(monkeypatch,failure):
    identity=Identity(user_id='alice',tenant_id='aurora',role='user')
    monkeypatch.setenv('EMPATH_AUTH_TOKENS',json.dumps({'dummy-token-for-test-only-000':identity.model_dump()}))
    def handler(request):
        assert request.url.path=='/account'
        if failure=='connect': raise httpx.ConnectError('synthetic private detail',request=request)
        return httpx.Response(503,json={'detail':'synthetic private detail'})
    original=httpx.Client
    monkeypatch.setattr(tools.httpx,'Client',lambda **kw:original(transport=httpx.MockTransport(handler),**kw))
    fn=tools.make_tools({'get_account'},identity)[0]
    assert fn()=={'error':'NimbusDesk operation unavailable','status':503}


def test_vector_store_connection_failure(monkeypatch):
    cfg=RagConfig(embedding_model='test',dimensions=2)
    monkeypatch.setattr('empath.rag.embedding',lambda _:SimpleNamespace(embed_query=lambda q:[1,0]))
    def unavailable(): raise OSError('synthetic database detail')
    monkeypatch.setattr('empath.rag.connect',unavailable)
    assert make_search_tool(cfg)('test')=={'error':'Knowledge search unavailable'}


def test_client_disconnect_closes_http_stream_and_journal(monkeypatch,callback_stub):
    closed=[]
    class Slow:
        async def astream(self,*args,**kwargs):
            try:
                yield {'ns':(),'type':'messages','data':(SimpleNamespace(type='AIMessageChunk',content='first'),{'langgraph_node':'model'})}
                await asyncio.sleep(60)
            finally:
                closed.append(True)
    monkeypatch.delenv('EMPATH_DATABASE_URL',raising=False)
    monkeypatch.setattr('empath.api.load_config',lambda _:object())
    monkeypatch.setattr('empath.api.create_agent',lambda _:Slow())
    monkeypatch.setattr('empath.api.build_input',lambda _,p:{})
    async def run():
        app=create_app(); sent=[]; first=asyncio.Event(); received=False
        async def receive():
            nonlocal received
            if not received:
                received=True
                return {'type':'http.request','body':b'{"prompt":"test"}','more_body':False}
            await first.wait()
            return {'type':'http.disconnect'}
        async def send(message):
            sent.append(message)
            if b'event: message.delta' in message.get('body',b''):
                first.set()
        scope={'type':'http','asgi':{'version':'3.0','spec_version':'2.3'},'http_version':'1.1',
               'method':'POST','scheme':'http','path':'/chat/stream','raw_path':b'/chat/stream',
               'query_string':b'','root_path':'','headers':[(b'content-type',b'application/json'),(b'idempotency-key',b'disconnect')],
               'client':('127.0.0.1',1),'server':('test',80)}
        async with app.router.lifespan_context(app):
            await asyncio.wait_for(app(scope,receive,send),timeout=5)
            rows=list(app.state.journal.rows.values())
            assert len(rows)==1 and rows[0]['status']=='cancelled' and rows[0]['result'] is None
        assert closed==[True]
        body=b''.join(m.get('body',b'') for m in sent)
        assert b'message.delta' in body and b'message.completed' not in body
    asyncio.run(run())
