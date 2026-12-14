import json
from pathlib import Path
import sys
from types import SimpleNamespace
from threading import Lock
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from evaluation import recover, run


def source():
    return ROOT/'evaluation/reference/baseline-eval-0151-partial'


def test_migrate_exact_report_preserves_quality_failure(tmp_path):
    dest=recover.migrate(source(),tmp_path)
    rows=run.load_jsonl(dest/'attempts.jsonl')
    assert len(rows)==19
    assert next(r for r in rows if r['case_id']=='eval-16')['status']=='mechanical_failure'
    assert not any(r['case_id']=='eval-20' for r in rows)
    assert json.loads((dest/'infrastructure-recovered.json').read_text())['case_id']=='eval-20'
    original=(source()/'attempts.jsonl').read_bytes().splitlines(keepends=True)
    assert (dest/'attempts.jsonl').read_bytes()==b''.join(l for l in original if json.loads(l)['case_id']!='eval-20')
    assert (dest/'original-0151'/'attempts.jsonl').read_bytes()==(source()/'attempts.jsonl').read_bytes()
    with pytest.raises(FileExistsError): recover.migrate(source(),tmp_path)


def test_migrate_rejects_altered_evidence(tmp_path):
    import shutil
    src=tmp_path/'source';shutil.copytree(source(),src)
    with (src/'attempts.jsonl').open('a') as f:f.write('\n')
    with pytest.raises(ValueError,match='hash mismatch'): recover.migrate(src,tmp_path/'reports')


def seed_failure():
    return dict(failure_phase='startup',infrastructure_error='CalledProcessError',violations=['infrastructure_error'],steps=[],diagnostics={'services':[{'Service':'seed','State':'exited','ExitCode':1},{'Service':'empath','State':'created'}]})


@pytest.mark.parametrize('patch',[{'failure_phase':'scenario'},{'infrastructure_error':'cleanup_failed'},{'steps':[{}]},{'violations':['infrastructure_error','cleanup_failed']},{'diagnostics':{}},{'failure_phase':'initial_state'}])
def test_never_retry_ambiguous_or_paid_failure(patch):
    assert not run.retryable_seed_failure({**seed_failure(),**patch})


def test_retry_once_and_preserve_first_failure(tmp_path,monkeypatch):
    calls=[]
    def fake(*args):
        calls.append(1);return seed_failure()
    monkeypatch.setattr(run,'attempt',fake)
    path=tmp_path/'events.jsonl'
    row=run.attempt_with_recovery(None,None,1,None,None,None,path)
    assert len(calls)==2 and row['startup_retries']==1
    assert run.load_jsonl(path)==[seed_failure()]
    assert run.critical_reason(row)=='infrastructure_failure'


def test_no_retry_for_paid_request(tmp_path,monkeypatch):
    row={**seed_failure(),'failure_phase':'scenario'}
    calls=[]
    monkeypatch.setattr(run,'attempt',lambda *a: calls.append(1) or row)
    assert run.attempt_with_recovery(None,None,1,None,None,None,tmp_path/'events')==row
    assert len(calls)==1 and not (tmp_path/'events').exists()


def test_migrated_run_resumes_only_missing_attempts(tmp_path,monkeypatch):
    from empath.evaluation.protocol import verify_protocol
    dest=recover.migrate(source(),tmp_path)
    a=SimpleNamespace(config='baseline',split='eval',repeat=2,mode='parallel',stop_after_errors=3,resume=recover.STAMP)
    cases=run.load_jsonl(ROOT/'evaluation/datasets/cases_eval.jsonl')
    calls=[]
    monkeypatch.setattr(run,'docker',lambda *a,**kw:None)
    monkeypatch.setattr(run.Stack,'run',lambda *a,**kw:None)
    from contextlib import contextmanager
    @contextmanager
    def stacks(*a):yield [SimpleNamespace(project='fake')]
    monkeypatch.setattr(run,'parallel_stacks',stacks)
    def fake(stack,case,repeat,*a):
        calls.append((repeat,case['case_id']))
        return dict(case_id=case['case_id'],repeat=repeat,status='manual_review_required',steps=[],violations=[])
    monkeypatch.setattr(run,'attempt',fake)
    run.run_locked(a,2,recover.STAMP,dest,cases,verify_protocol(ROOT),run.argparse.ArgumentParser())
    assert len(calls)==29 and (1,'eval-20') in calls and (1,'eval-16') not in calls
    assert len(run.load_jsonl(dest/'attempts.jsonl'))==48


def test_seed_diagnostics_extract_only_known_safe_line(monkeypatch):
    def fake(cmd,**kw):
        if cmd[-1]=='seed':
            return SimpleNamespace(stdout='secret abc\nDeployment check failed at seed: ReadTimeout; verify configuration and dependencies.\n')
        return SimpleNamespace(stdout='')
    monkeypatch.setattr(run.subprocess,'run',fake)
    stack=run.Stack('empath-eval-test',{},'x')
    result=stack.diagnostics()
    assert result['seed_error_types']==['ReadTimeout'] and 'secret' not in json.dumps(result)


def test_resume_evidence_tamper_is_detected(tmp_path):
    dest=recover.migrate(source(),tmp_path)
    recover.validate_recovered_run(dest)
    path=dest/'attempts.jsonl'
    path.write_bytes(path.read_bytes().replace(b'"eval-16"',b'"eval-99"',1))
    with pytest.raises(ValueError,match='retained attempt evidence changed'):
        recover.validate_recovered_run(dest)
