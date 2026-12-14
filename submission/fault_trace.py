"""Actual controlled trace capture using the existing API and retry code, no LLM API."""
import asyncio
import json
import os
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from empath import observability as obs
from empath.api import create_app
from empath.reliability import Budget, Limits, invoke_readonly


def export(spans):
    allowed={'request.id','request.outcome','request.ttft_ms','request.error_type','http.status_code','llm.outcome','llm.error_type','llm.cost_status','llm.model','agent.attempt','attempt','http.route'}
    return [{'trace_id':f'{s.context.trace_id:032x}','span_id':f'{s.context.span_id:016x}',
             'parent_span_id':f'{s.parent.span_id:016x}' if s.parent else None,
             'name':s.name,'start_time_unix_nano':s.start_time,'duration_ms':(s.end_time-s.start_time)/1e6,
             'attributes':{k:v for k,v in s.attributes.items() if k in allowed},'status':s.status.status_code.name}
            for s in spans]


def capture():
    exporter=InMemorySpanExporter();provider=TracerProvider();provider.add_span_processor(SimpleSpanProcessor(exporter))
    # Explicit dummy environment. No provider construction, no network, no persisted user data.
    with patch.dict(os.environ,{'EMPATH_INSECURE_LOCAL':'1','EMPATH_OTEL':'0','EMPATH_LIMITS':'{"timeout_seconds":0.1}'},clear=True),patch.object(obs.trace,'get_tracer',provider.get_tracer):
        class Slow:
            async def astream(self,*args,**kwargs):
                yield {'ns':(),'type':'messages','data':(SimpleNamespace(type='AIMessageChunk',content='partial'),{'langgraph_node':'model'})}
                await asyncio.sleep(10)
        with patch('empath.api.load_config',lambda _:object()),patch('empath.api.create_agent',lambda _:Slow()),patch('empath.api.build_input',lambda _,p:{}):
            with TestClient(create_app()) as client:
                response=client.post('/chat/stream',json={'prompt':'synthetic timeout'})
                rid=json.loads(response.text.splitlines()[1][6:])['request_id']
                journal=client.get('/requests/'+rid).json()
                assert 'limit_reached' in response.text and 'request.completed' not in response.text and journal['status']=='failed'
        limit={'kind':'controlled_timeout','request_id':rid,'journal':journal,'spans':export(exporter.get_finished_spans())}
        assert any(s['name']=='chat.request' and s['attributes'].get('request.outcome')=='limit' for s in limit['spans'])
        exporter.clear()
        calls=[]
        class Transient(Exception):status_code=503
        class RetryModel:
            async def ainvoke(self,*args,**kwargs):
                handler=kwargs['config']['callbacks'][0];run_id=uuid4()
                handler.on_chat_model_start({},[],run_id=run_id,invocation_params={'model':'controlled-fake'})
                calls.append(1)
                if len(calls)==1:
                    exc=Transient('synthetic');handler.on_llm_error(exc,run_id=run_id);raise exc
                handler.on_llm_end(SimpleNamespace(generations=[]),run_id=run_id);return 'ok'
        async def scenario():
            with obs.span('controlled.readonly.retry'):
                budget=Budget(Limits(timeout_seconds=3,max_readonly_attempts=2))
                async def prepare():return RetryModel(),{}
                try:return await invoke_readonly(budget,prepare,None,attempts=2)
                finally:budget.telemetry.close()
        assert asyncio.run(scenario())=='ok' and len(calls)==2
        retry={'kind':'controlled_readonly_recovery','model_attempts':len(calls),'injected_status':503,'result':'ok','spans':export(exporter.get_finished_spans())}
        assert sum(s['name']=='agent.attempt' for s in retry['spans'])==2
    provider.shutdown()
    return {'source':'controlled in-process fake, no paid generation','limit':limit,'recovery':retry}


if __name__=='__main__':
    print(json.dumps(capture(),ensure_ascii=False))
