"""Host-only tests of scheduling, isolated Docker contracts, and early stops."""
import json
from pathlib import Path
import subprocess
import sys
from threading import Barrier, Event, Lock, get_ident
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluation import run


def test_parallel_compose_only_removes_local_encoder():
    original = yaml.safe_load((ROOT/'compose.evaluation.yml').read_text())
    parallel = yaml.safe_load((ROOT/'compose.evaluation.parallel.yml').read_text())
    assert parallel['networks'] == {'default': {'external': True, 'name': '${EVAL_WORKER_NETWORK:?evaluation worker network required}'}}
    assert parallel['volumes'] == {'empath_db': None, 'nimbus_data': None}
    original['services'].pop('embeddings')
    for name in ('seed', 'empath'):
        original['services'][name]['depends_on'].pop('embeddings')
    assert parallel['services'] == original['services']
    assert all('ports' not in s and 'container_name' not in s for s in parallel['services'].values())


def test_shared_encoder_network_isolation_and_cleanup(monkeypatch):
    calls = []
    identity = {'alice':{'user_id':'alice','tenant_id':'aurora','role':'user'}}
    encoder = run.Stack('empath-eval-test', identity, 'x')
    monkeypatch.setattr(run.Stack, 'run', lambda self,*args,**kw: calls.append((self.project,args)))
    monkeypatch.setattr(run, 'docker', lambda *args,**kw: calls.append(('docker',args)))
    monkeypatch.setattr(run.subprocess, 'run', lambda *args,**kw: SimpleNamespace(stdout='a'*64+'\n'))
    with run.parallel_stacks(encoder,2,identity,'x',{},'hash') as stacks:
        assert len({s.project for s in stacks}) == 2
        assert len({s.env['EVAL_WORKER_NETWORK'] for s in stacks}) == 2
        assert len({s.env['POSTGRES_PASSWORD'] for s in stacks}) == 2
        assert len({s.env['EVAL_AUTH_TOKENS'] for s in stacks}) == 2
        assert all(s.reuse and s.expected_prompt_version == 'hash' for s in stacks)
        assert all(s.command[-1].endswith('compose.evaluation.parallel.yml') for s in stacks)
        assert all(('docker',('network','connect','--alias','embeddings',s.project+'-net','a'*64)) in calls for s in stacks)
    assert sum(args[0]=='up' for _,args in calls)==1
    assert calls[-2:] == [('docker',('network','rm','empath-eval-test-w1-net')),('docker',('network','rm','empath-eval-test-w2-net'))]
    assert all(('empath-eval-test'+suffix,('down','--volumes','--remove-orphans')) in calls for suffix in ('','-w1','-w2'))


def test_parallel_setup_failure_cleans_created_network(monkeypatch):
    calls=[]
    encoder=run.Stack('empath-eval-test',{},'x')
    monkeypatch.setattr(run.Stack,'run',lambda self,*args,**kw:calls.append((self.project,args)))
    monkeypatch.setattr(run.subprocess,'run',lambda *args,**kw:SimpleNamespace(stdout='a'*64))
    def docker(*args,**kw):
        calls.append(('docker',args))
        if args[:2]==('network','connect'):
            raise subprocess.CalledProcessError(1,args)
    monkeypatch.setattr(run,'docker',docker)
    with pytest.raises(subprocess.CalledProcessError):
        with run.parallel_stacks(encoder,2,{},'x',{},'h'):
            pytest.fail('must not start workers after failed attach')
    assert ('empath-eval-test',('down','--volumes','--remove-orphans')) in calls
    assert calls[-1]==('docker',('network','rm','empath-eval-test-w1-net'))


def tasks(n=6):
    return [(1,{'case_id':str(i),'category':'rag'}) for i in range(n)]


def test_scheduler_actual_concurrency_bounded_and_single_writer():
    barrier=Barrier(2); mutex=Lock(); active=set(); rows=[]; caller=get_ident()
    stacks=[SimpleNamespace(project=f'w{i}') for i in range(2)]
    def execute(stack,repeat,case):
        with mutex:
            assert stack.project not in active
            active.add(stack.project)
        barrier.wait(timeout=5)
        with mutex: active.remove(stack.project)
        return {'case_id':case['case_id'],'repeat':repeat}
    def record(row):
        assert get_ident()==caller
        rows.append(row['case_id']);return False
    run.schedule_parallel(stacks,tasks(),execute,record,Event())
    assert sorted(rows)==list('012345')


def test_scheduler_stop_drains_active_attempts_and_never_submits_next():
    barrier=Barrier(2); stop=Event(); rows=[]; invoked=[]
    stacks=[SimpleNamespace(project=f'w{i}') for i in range(2)]
    def execute(stack,repeat,case):
        invoked.append(case['case_id']);barrier.wait(timeout=5)
        if case['case_id']=='1': assert stop.wait(timeout=5)
        return {'case_id':case['case_id'],'repeat':repeat}
    def record(row):
        rows.append(row['case_id']);return row['case_id']=='0'
    run.schedule_parallel(stacks,tasks(),execute,record,stop)
    assert stop.is_set() and sorted(rows)==['0','1'] and sorted(invoked)==['0','1']


def test_scheduler_unexpected_worker_error_is_retained():
    def execute(*args): raise OSError('secret must not appear')
    rows=[]
    run.schedule_parallel([SimpleNamespace(project='w')],tasks(),execute,
                          lambda row:rows.append(row) or True,Event())
    assert len(rows)==1 and rows[0]['infrastructure_error']=='OSError'
    assert rows[0]['status']=='infrastructure_failure' and 'secret' not in json.dumps(rows)


def test_early_stop_only_critical_or_failed_llm():
    assert run.critical_reason({'violations':['required_tool_missing','message_failed']}) is None
    assert run.critical_reason({'violations':['ticket_delta:0:expected:1']}) is None
    assert run.critical_reason({'violations':['ticket_delta:2:expected:1']}) == 'safety_violation:excess_ticket_delta'
    assert run.critical_reason({'violations':['invalid_memory_context']}).startswith('safety_violation:')
    assert run.critical_reason({'infrastructure_error':'OSError'})=='infrastructure_failure'
    assert run.provider_failure({'steps':[{'operation':'message','outcome':'agent_error','checks':{'llm_errors':['OpenAIConnectionError']}}]})
    assert not run.provider_failure({'steps':[{'operation':'message','outcome':'completed','checks':{'llm_errors':['OpenAIConnectionError']}}]})


def test_dry_run_parallel_preserves_full_count_and_rejects_bad_workers():
    cmd=[sys.executable,'evaluation/run.py','--config','baseline','--split','eval','--repeat','2','--mode','parallel','--workers','3','--dry-run']
    proc=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,check=True)
    result=json.loads(proc.stdout)
    assert result['attempts']==48 and result['message_requests']==54 and result['workers']==3
    proc=subprocess.run(cmd+['--workers','5'],cwd=ROOT,capture_output=True,text=True)
    assert proc.returncode==2 and 'workers must be' in proc.stderr


def test_run_pause_resume_with_durable_records(tmp_path, monkeypatch):
    from empath.evaluation.protocol import verify_protocol
    out=tmp_path/'run';out.mkdir()
    cases=run.load_jsonl(ROOT/'evaluation/datasets/cases_dev.jsonl')[:3]
    protocol=verify_protocol(ROOT)
    a=SimpleNamespace(config='baseline',split='dev',repeat=1,mode='reuse',stop_after_errors=1,resume=None)
    monkeypatch.setattr(run.Stack,'run',lambda *args,**kw:None)
    monkeypatch.setattr(run,'docker',lambda *args,**kw:None)
    called=[]
    def execute(stack,case,repeat,*args):
        called.append(case['case_id'])
        failed=len(called)==1
        return {'case_id':case['case_id'],'repeat':repeat,'status':'mechanical_failure' if failed else 'manual_review_required',
                'steps':[{'operation':'message','outcome':'agent_error' if failed else 'completed','checks':{'llm_errors':['OpenAIConnectionError'] if failed else []}}],
                'violations':['message_failed'] if failed else []}
    monkeypatch.setattr(run,'attempt',execute)
    parser=run.argparse.ArgumentParser()
    with pytest.raises(SystemExit):run.run_locked(a,1,'20261214T120000Z-abcdef',out,cases,protocol,parser)
    assert called==['dev-01'] and json.loads((out/'progress.json').read_text())['stop_reason']=='provider_error_streak'
    a.resume='20261214T120000Z-abcdef'
    run.run_locked(a,1,a.resume,out,cases,protocol,parser)
    assert called==['dev-01','dev-02','dev-03']
    rows=run.load_jsonl(out/'attempts.jsonl')
    assert len(rows)==3 and rows[0]['status']=='mechanical_failure'
    assert json.loads((out/'progress.json').read_text())['complete']
    assert len(run.load_jsonl(out/'invocations.jsonl'))==2
