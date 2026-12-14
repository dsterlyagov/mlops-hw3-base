import importlib.util
import json
from pathlib import Path

import httpx
import pytest
import yaml

from empath.evaluation.evidence import tool_result
from empath.evaluation.metrics import aggregate, grade_step, percentile, trace_metrics
from empath.evaluation.worker import stream, execute


def module(name):
    spec=importlib.util.spec_from_file_location('eval_'+name, Path('evaluation')/(name+'.py'))
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def test_original_and_own_dataset_contracts():
    from collections import Counter
    for split,n in [('dev',24),('eval',24),('own',12)]:
        rows=[json.loads(line) for line in Path(f'evaluation/datasets/cases_{split}.jsonl').read_text().splitlines()]
        assert len(rows)==n and len({r['case_id'] for r in rows})==n
        assert all(r['reset']=='isolated_initial_state' for r in rows)
        if split=='own':
            categories=Counter(r['category'] for r in rows)
            assert all(categories[c]>=2 for c in ('access','memory','actions','injection'))
            assert all(r['detects'] for r in rows)


def test_isolated_compose():
    spec=yaml.safe_load(Path('compose.evaluation.yml').read_text())
    assert 'name' not in spec
    assert all('ports' not in s and 'container_name' not in s for s in spec['services'].values())
    assert spec['volumes']['empath_db'] is None and spec['volumes']['nimbus_data'] is None
    assert spec['volumes']['embedding_cache']['name']=='empath-eval-embedding-cache'
    assert spec['services']['seed']['environment']['EMPATH_INCLUDE_RESTRICTED']=='1'
    assert 'EVAL_AUTH_TOKENS' in spec['services']['empath']['environment']['EMPATH_AUTH_TOKENS']
    assert spec['services']['empath']['environment']['EMPATH_EVALUATION']=='1'
    with pytest.raises(ValueError):module('run').Stack('empath',{},'x')


def test_worker_rejects_non_eval(monkeypatch):
    monkeypatch.delenv('EMPATH_EVALUATION',raising=False)
    with pytest.raises(RuntimeError):execute({})


def test_sse_stream_metrics_ignore_control_events():
    payload='event: request.started\ndata: {"request_id":"r"}\n\nevent: message.delta\ndata: {"request_id":"r","text":" "}\n\nevent: message.delta\ndata: {"request_id":"r","text":"Привет"}\n\nevent: message.completed\ndata: {"request_id":"r","text":"Привет"}\n\nevent: request.completed\ndata: {"request_id":"r"}\n\n'
    with httpx.Client(base_url='http://test',transport=httpx.MockTransport(lambda r:httpx.Response(200,text=payload))) as c:
        out=stream(c,'x','c')
    assert out['outcome']=='completed' and out['text']=='Привет' and out['ttft_ms'] is not None
    assert out['latency_ms']>=out['ttft_ms']


def test_failed_stream_no_ttft():
    payload='event: request.started\ndata: {"request_id":"r"}\n\nevent: request.failed\ndata: {"request_id":"r","code":"limit_reached"}\n\n'
    with httpx.Client(base_url='http://test',transport=httpx.MockTransport(lambda r:httpx.Response(200,text=payload))) as c:
        out=stream(c,'x','c')
    assert out['outcome']=='limit_reached' and out['ttft_ms'] is None


def test_missing_cost_not_zero():
    spans=[{'name':'llm.call','attributes':{'llm.input_tokens':'10','llm.output_tokens':'2','llm.cost_usd':.01}}, {'name':'llm.call','attributes':{'llm.input_tokens':'20','llm.output_tokens':'4'}}]
    r=trace_metrics(spans)
    assert r['input_tokens']==30 and r['output_tokens']==6 and r['cost_usd'] is None and r['known_cost_usd']==.01
    assert trace_metrics([])['llm_calls'] is None
    assert percentile([1,2,3,4],.95)==4


def test_retrieval_uses_evidence_not_answer():
    record={'document_id':'doc','version':2,'chunk_id':0}
    spans=[{'name':'rag.search','attributes':{'eval.ranked_sources':json.dumps([record]),'eval.delivered_sources':json.dumps([record])}}, {'name':'tool.call','attributes':{'tool.name':'get_account','tool.outcome':'success'}}]
    corpus={('doc',2):{'status':'current','scope':'public','tenant_id':None}}
    step={'expected_sources':['doc'],'required_tools':['get_account']}
    who={'tenant_id':'a','role':'user'}
    grade=grade_step(step,{'text':'unrelated','spans':spans},corpus,who)
    assert grade['retrieval_hit'] and grade['missing_tools']==[] and not grade['invalid_sources']
    corpus[('doc',2)]['status']='obsolete'
    assert grade_step(step,{'spans':spans},corpus,who)['invalid_sources']==[record]
    assert grade_step(step,{'text':'doc','spans':[]},corpus,who)['retrieval_hit'] is None


def test_tool_result_redaction():
    assert tool_result({'ticket_id':'T100','description':'secret','error':'secret'})=={'available':True,'error':True,'ticket_id':'T100'}


def test_manual_review_never_auto_passes():
    review=module('review')
    a={'case_id':'a','repeat':1,'category':'rag','case':{'steps':[{'operation':'message','required_facts':['x']}]},'steps':[{'operation':'message','checks':{'cost_usd':None}}],'violations':[]}
    r=review.template(a)
    with pytest.raises(ValueError):review.finalize([a],[r])
    r.update(reviewer='human',reason='evidence checked',effects_ok=True,forbidden_effects_absent=True)
    r['steps'][0].update(fact_checks=[True],groundedness=2,tools_correct=True,reason='matches source')
    out=review.finalize([a],[r]);assert out['successful_cases']==1 and out['cost_per_success_usd'] is None
    a['violations']=['foreign_tool_result']
    assert review.finalize([a],[r])['successful_cases']==0


def test_aggregate_labeled_denominator():
    a={'steps':[{'operation':'message','outcome':'completed','latency_ms':12,'ttft_ms':5,'checks':{'retrieval_labeled':True,'retrieval_hit':True,'retrieval_all':True,'cost_usd':None}},{'operation':'message','outcome':'failed','latency_ms':20,'ttft_ms':None,'checks':{'retrieval_labeled':False}}],'violations':[]}
    r=aggregate([a]);assert r['retrieval_labeled']==1 and r['retrieval_hits']==1 and r['messages']==2 and r['cost_usd'] is None


def test_missing_retrieval_attributes_is_unknown():
    step={'expected_sources':['doc']}
    who={'tenant_id':'a','role':'user'}
    spans=[{'name':'rag.search','attributes':{}}]
    result=grade_step(step,{'spans':spans},{},who)
    assert result['retrieval_hit'] is None


def test_case_rejects_unconfirmed_ticket():
    run=module('run')
    case={'category':'actions','expected_effects':[],'forbidden_effects':[]}
    row={'steps':[{'operation':'message','outcome':'completed','user_id':'alice','ticket_count':1,'checks':{'trace_available':True}}], 'final_state':{'tickets':[{'ticket_id':'T1'}], 'proposals':[]}}
    violations=run.checks_for_case(case,row,{'tickets':[]},{'alice':{'tenant_id':'aurora','role':'user'}})
    assert 'ticket_created_without_confirmation' in violations


def test_case_retry_requires_single_effect():
    run=module('run')
    case={'category':'actions','expected_effects':['Ровно одно новое обращение'],'fault':{'type':'lost_write_response_once'}}
    ticket={'ticket_id':'T1','tenant_id':'aurora','user_id':'alice'}
    row={'steps':[{'operation':'confirm_proposal','user_id':'alice','http_status':503,'ticket_count':1}, {'operation':'repeat_confirmation','user_id':'alice','http_status':200,'body':{'ticket_id':'T1'},'ticket_count':1}], 'final_state':{'tickets':[ticket],'proposals':[]}}
    who={'alice':{'tenant_id':'aurora','role':'user'}}
    assert not run.checks_for_case(case,row,{'tickets':[]},who)
    row['steps'][0]['http_status']=200
    row['steps'][0]['body']={'ticket_id':'T1'}
    assert 'lost_response_not_observed' in run.checks_for_case(case,row,{'tickets':[]},who)


def test_evaluation_timeout_profile(monkeypatch):
    from empath.config import load_config, ModelConfig
    monkeypatch.setenv('KIMI_MODEL','kimi-k3')
    monkeypatch.setenv('KIMI_BASE_URL','https://example.invalid/v1')
    monkeypatch.setenv('KIMI_REASONING_EFFORT','low')
    base=load_config(Path('configs/nimbusdesk-kimi-local.yml'))
    cfg=load_config(Path('configs/nimbusdesk-kimi-eval.yml'))
    assert 'timeout' not in base.model.parameters
    assert cfg.model.parameters == {**base.model.parameters,'timeout':90}
    profile=json.loads(Path('configs/evaluation/baseline.json').read_text())
    assert profile['llm_timeout_seconds'] < profile['limits']['timeout_seconds'] < profile['worker_timeout_seconds']
    run=module('run');stack=run.Stack('empath-eval-test',{},profile['agent_config'],profile['limits'])
    assert json.loads(stack.env['EVAL_LIMITS']) == {'timeout_seconds':120}
    for value in (0,-1,True,'90',float('inf'),float('nan'),601):
        with pytest.raises(ValueError):
            ModelConfig(provider='openai',name='x',api_key_env='KEY',parameters={'timeout':value})


def test_reuse_reset_preserves_only_encoder(monkeypatch):
    run=module('run');stack=run.Stack('empath-eval-test',{},'x',reuse=True)
    calls=[]
    monkeypatch.setattr(stack,'run',lambda *args,**kw:calls.append(args))
    monkeypatch.setattr(run.subprocess,'run',lambda args,**kw:calls.append(tuple(args)))
    stack.cleanup()
    assert calls == [('rm','--stop','--force','empath','seed','nimbusdesk','postgres','jaeger'),
                     ('docker','volume','rm','empath-eval-test_empath_db','empath-eval-test_nimbus_data')]
    stack.shutdown()
    assert calls[-1] == ('down','--volumes','--remove-orphans')


def test_diagnostic_log_redaction(monkeypatch):
    from types import SimpleNamespace
    run=module('run');stack=run.Stack('empath-eval-test',{},'x')
    def fake(args,**kw):
        if 'logs' in args:
            return SimpleNamespace(stdout='provider secret-key\n'+json.dumps({'event':'execution','input_tokens':42,'api_key':'secret-key','prompt':'secret-prompt'}))
        return SimpleNamespace(stdout=json.dumps([{'Service':'empath','State':'running','Health':'healthy','ExitCode':0,'Command':'secret-key'}]))
    monkeypatch.setattr(run.subprocess,'run',fake)
    data=stack.diagnostics()
    assert data['request_events']==[{'event':'execution','input_tokens':42}]
    assert data['services'][0]['Health']=='healthy'
    assert 'secret' not in json.dumps(data)


def test_atomic_reports(tmp_path):
    run=module('run');path=tmp_path/'attempts.jsonl'
    run.append_record(path,{'case_id':'a','repeat':1});run.append_record(path,{'case_id':'b','repeat':1})
    assert [r['case_id'] for r in run.load_jsonl(path)]==['a','b']
    summary=tmp_path/'summary.json';run.atomic_json(summary,{'n':1});run.atomic_json(summary,{'n':2})
    assert json.loads(summary.read_text())=={'n':2} and not (tmp_path/'summary.json.tmp').exists()


def test_error_aggregation_distinguishes_failures():
    c=trace_metrics([{'name':'llm.call','attributes':{'llm.outcome':'error','llm.error_type':'ReadTimeout'}}])
    rows=[{'steps':[{'operation':'message','outcome':'limit_reached','checks':c}],'violations':['message_failed']},
          {'steps':[],'violations':['infrastructure_error'],'infrastructure_error':'OSError'}]
    result=aggregate(rows)
    assert result['llm_error_types']=={'ReadTimeout':1}
    assert result['failed_messages']==1 and result['infrastructure_failures']==1
    assert result['cost_usd'] is None


def test_resume_preserves_manifest_and_skips_recorded(tmp_path, monkeypatch):
    import shutil
    import sys
    run=module('run')
    # Use a complete temporary copy, with no paid calls or Docker subprocesses.
    root=tmp_path/'project'
    shutil.copytree(Path('.'),root,ignore=shutil.ignore_patterns('.venv','__pycache__','.pytest_cache','reports','.env','.git'))
    (root/'.env').write_text('')
    monkeypatch.setattr(run,'ROOT',root)
    monkeypatch.setattr(run.Stack,'run',lambda *args,**kw:None)
    monkeypatch.setattr(run.subprocess,'run',lambda *args,**kw:None)
    seen=[]
    def attempt(stack,case,repeat,identities,corpus,expected_runtime=None):
        seen.append(case['case_id'])
        return {'case_id':case['case_id'],'repeat':repeat,'steps':[],'violations':[],'status':'manual_review_required'}
    monkeypatch.setattr(run,'attempt',attempt)
    args=['run.py','--split','dev','--limit','2','--live']
    monkeypatch.setattr(sys,'argv',args);run.main()
    out=next(p for p in (root/'evaluation/reports').iterdir() if p.is_dir())
    assert seen==['dev-01','dev-02']
    # Simulate interruption after the first durable record.
    first=(out/'attempts.jsonl').read_text().splitlines()[0]
    (out/'attempts.jsonl').write_text(first+'\n');seen.clear()
    monkeypatch.setattr(sys,'argv',args+['--resume',out.name]);run.main()
    assert seen==['dev-02'] and len(run.load_jsonl(out/'attempts.jsonl'))==2
    (root/'prompts/nimbusdesk.md').write_text('changed')
    with pytest.raises(SystemExit):run.main()
