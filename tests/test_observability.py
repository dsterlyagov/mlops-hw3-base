import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from empath import observability as obs


def test_stream_trace_and_redaction(monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(obs.trace, 'get_tracer', provider.get_tracer)
    records = []
    monkeypatch.setattr(obs, 'summary', lambda **kw: records.append(kw))
    async def app(scope, receive, send):
        await send({'type':'http.response.start', 'status':200})
        for name, data in [('request.started', {}), ('message.delta', {'text':' '}),
                           ('message.delta', {'text':'PRIVATE TEXT'}), ('request.completed', {})]:
            await send({'type':'http.response.body', 'body':f'event: {name}\ndata: {json.dumps(data)}\n\n'.encode()})
    async def send(message):
        pass
    asyncio.run(obs.RequestTelemetry(app)({'type':'http','path':'/chat/stream'}, None, send))
    attrs = exporter.get_finished_spans()[0].attributes
    assert attrs['request.outcome']=='completed' and attrs['request.ttft_ms']>=0
    assert 'PRIVATE TEXT' not in str(attrs)+str(records)
    provider.shutdown()


def test_no_ttft_for_service_events(monkeypatch):
    records=[]
    monkeypatch.setattr(obs,'summary',lambda **kw: records.append(kw))
    async def app(scope, receive, send):
        await send({'type':'http.response.start','status':200})
        await send({'type':'http.response.body','body':b'event: request.failed\ndata: {"code":"limit_reached"}\n\n'})
    async def send(message):
        pass
    asyncio.run(obs.RequestTelemetry(app)({'type':'http','path':'/chat/stream'},None,send))
    assert records[0]['ttft_ms'] is None and records[0]['outcome']=='limit'


def test_calls_usage_and_error_redaction(monkeypatch):
    exporter=InMemorySpanExporter()
    provider=TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(obs.trace,'get_tracer',provider.get_tracer)
    with obs.span('root'):
        calls=obs.Calls()
        rid=uuid4()
        calls.start('llm.call',rid,invocation_params={'model':'test-model','api_key':'secret-key'})
        calls.token(rid,'secret-text')
        calls.end(rid,SimpleNamespace(generations=[[SimpleNamespace(message=SimpleNamespace(usage_metadata={'input_tokens':10,'output_tokens':3}))]]))
        calls.start('tool.call',uuid4())
        calls.close()
    spans=exporter.get_finished_spans()
    llm=next(s for s in spans if s.name=='llm.call')
    root=next(s for s in spans if s.name=='root')
    assert llm.parent.span_id==root.context.span_id
    assert calls.tokens_in==10 and calls.tokens_out==3
    assert llm.attributes['llm.input_tokens']==10 and llm.attributes['llm.ttft_ms']>=0
    assert 'secret' not in str([s.attributes for s in spans])
    assert next(s for s in spans if s.name=='tool.call').status.status_code.name=='ERROR'
    provider.shutdown()


def test_cost_cache_and_missing():
    rates = {'kimi-k3': {'input': 3, 'cache_read': .3, 'cache_creation': 3, 'output': 15}}
    usage = {'input_tokens': 1000, 'output_tokens': 100,
             'input_token_details': {'cache_read': 500, 'cache_creation': 200}}
    import pytest
    cost, status = obs.calculate_cost('kimi-k3', [usage], rates)
    assert status == 'estimated'
    assert cost == pytest.approx((300*3 + 500*.3 + 200*3 + 100*15)/1e6)
    assert obs.calculate_cost('unknown', [usage], rates)[1] == 'pricing_not_configured'
    assert obs.calculate_cost('kimi-k3', [{'input_tokens': 100, 'output_tokens': 2}], rates)[1] == 'cache_usage_unavailable'
    usage['input_token_details']['cache_read'] = 2000
    assert obs.calculate_cost('kimi-k3', [usage], rates)[1] == 'invalid_usage'


def test_tool_metadata_and_attempt(monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(obs.trace, 'get_tracer', provider.get_tracer)
    with obs.span('agent.attempt') as attempt:
        calls = obs.Calls()
        calls.prompt_version = 'a'*64
        calls.attempt = 2
        rid = uuid4()
        calls.start('tool.call', rid, tool_name='get_account')
        calls.end(rid, failed=True, error_type='TimeoutError')
        parent_id = attempt.get_span_context().span_id
    tool = next(s for s in exporter.get_finished_spans() if s.name == 'tool.call')
    assert tool.parent.span_id == parent_id
    assert tool.attributes['tool.name'] == 'get_account'
    assert tool.attributes['tool.outcome'] == 'error'
    assert tool.attributes['tool.error_type'] == 'TimeoutError'
    assert tool.attributes['agent.attempt'] == 2
    assert tool.attributes['prompt.version'] == 'a'*64
    provider.shutdown()


def test_stream_split_frames(monkeypatch):
    records = []
    monkeypatch.setattr(obs, 'summary', lambda **kw: records.append(kw))
    async def app(scope, receive, send):
        await send({'type': 'http.response.start', 'status': 200})
        for body in (b'event: message.delta\ndata: {"te', b'xt":"hello"}\n',
                     b'\nevent: request.completed\ndata: {}\n\n'):
            await send({'type': 'http.response.body', 'body': body})
    async def send(message):
        pass
    asyncio.run(obs.RequestTelemetry(app)({'type':'http','path':'/chat/stream'}, None, send))
    assert records[0]['outcome'] == 'completed'
    assert records[0]['ttft_ms'] is not None


def test_budget_callbacks_parent_and_tool_name(monkeypatch, callback_stub):
    from empath.reliability import Budget, Limits
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(obs.trace, 'get_tracer', provider.get_tracer)
    with obs.span('request'):
        budget = Budget(Limits())
        with obs.span('agent.attempt') as attempt:
            handler = budget.options(None)['config']['callbacks'][0]
            rid = uuid4()
            handler.on_tool_start(None, 'private args', name='get_account', run_id=rid)
            handler.on_tool_end(SimpleNamespace(status='error'), run_id=rid)
            parent_id = attempt.get_span_context().span_id
    tool = next(s for s in exporter.get_finished_spans() if s.name == 'tool.call')
    assert tool.parent.span_id == parent_id
    assert tool.attributes['tool.name'] == 'get_account'
    assert tool.attributes['tool.outcome'] == 'error'
    assert 'private args' not in str(tool.attributes)
    provider.shutdown()


def test_llm_failure_class_only(monkeypatch, callback_stub):
    from empath.reliability import Budget, Limits
    from empath.api import error_code
    from httpx import ReadTimeout
    exporter=InMemorySpanExporter()
    provider=TracerProvider();provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(obs.trace,'get_tracer',provider.get_tracer)
    with obs.span('request'):
        budget=Budget(Limits());handler=budget.options(None)['config']['callbacks'][0]
        rid=uuid4();handler.on_chat_model_start({},[],run_id=rid,invocation_params={'model':'kimi-k3'})
        error=ReadTimeout('secret-key-in-error')
        handler.on_llm_error(error,run_id=rid)
        assert error_code(error)=='limit_reached'
    spans=exporter.get_finished_spans()
    llm=next(s for s in spans if s.name=='llm.call')
    assert llm.attributes['llm.outcome']=='error'
    assert llm.attributes['llm.error_type']=='ReadTimeout'
    assert llm.attributes['llm.cost_status']=='usage_unavailable'
    assert next(s for s in spans if s.name=='request').attributes['request.error_type']=='ReadTimeout'
    assert 'secret-key' not in str([s.attributes for s in spans])
    provider.shutdown()
