"""Synthetic comparator tests only: no real model calls and no fabricated report artifacts."""
import json
from pathlib import Path
import shutil
import sys
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from empath.evaluation.protocol import LOCK, file_digest, verify_protocol
from evaluation.compare import compare
from evaluation.review import template


def dump(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False))


def dump_lines(path, rows):
    path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))


def test_frozen_candidate_prompt_only():
    lock=verify_protocol(ROOT)
    assert lock['prompt_sha256']['baseline']=='17a19d9c54a527807d4e23799df26c28f9e201442d238144356b64f22e4b3c77'
    assert lock['prompt_sha256']['candidate']!=lock['prompt_sha256']['baseline']
    base=json.loads((ROOT/'configs/evaluation/baseline.json').read_text())
    cand=json.loads((ROOT/'configs/evaluation/candidate.json').read_text())
    assert {k:v for k,v in base.items() if k not in ('profile','agent_config')} == {k:v for k,v in cand.items() if k not in ('profile','agent_config')}


def test_freeze_refuses_modified_corpus(tmp_path):
    root=tmp_path/'project'
    shutil.copytree(ROOT,root,ignore=shutil.ignore_patterns('.venv','__pycache__','reports','reference','.env','.git'))
    with (root/'data/knowledge.jsonl').open('a') as f: f.write('\n')
    with pytest.raises(ValueError,match='data/knowledge.jsonl'):
        verify_protocol(root)


def test_candidate_dry_run_no_provider():
    proc=subprocess.run([sys.executable,'evaluation/run.py','--config','candidate','--split','dev','--limit','1','--dry-run'],cwd=ROOT,capture_output=True,text=True,check=True)
    assert json.loads(proc.stdout)=={'cases':['dev-01'],'attempts':1,'message_requests':1}
    # Reject a live own holdout run with only one repetition before any Docker/LLM call.
    proc=subprocess.run([sys.executable,'evaluation/run.py','--config','candidate','--split','own','--live'],cwd=ROOT,capture_output=True,text=True)
    assert proc.returncode==2 and 'at least two repeats' in proc.stderr


@pytest.fixture
def matched(tmp_path):
    lock=verify_protocol(ROOT)
    cases=[json.loads(l) for l in (ROOT/'evaluation/datasets/cases_eval.jsonl').read_text().splitlines()]
    result=[]
    for name in ('baseline','candidate'):
        path=tmp_path/name;path.mkdir();result.append(path)
        profile=json.loads((ROOT/f'configs/evaluation/{name}.json').read_text())
        manifest={'version':'0.15.2','profile':name,'profile_definition':profile,'agent_config':profile['agent_config'],
                  'endpoint':'/chat/stream','mode':'reuse','workers':1,'stop_after_errors':3,'split':'eval','repeat':2,'cases':[c['case_id'] for c in cases],
                  'experiment_id':lock['experiment_id'],'experiment_sha256':file_digest(ROOT/LOCK),'files':lock['files'],
                  'created_at':'synthetic-test-'+name}
        dump(path/'manifest.json',manifest)
        dump(path/'progress.json',{'complete':True,'runner_error':None,'workers':1,'recorded_attempts':48,'planned_attempts':48})
        attempts=[];reviews=[]
        for repeat in (1,2):
            for i,case in enumerate(cases):
                steps=[]
                for s in case['steps']:
                    t={'operation':s['operation']}
                    if s['operation']=='message':
                        t.update(outcome='completed',latency_ms=1000,ttft_ms=500,
                                 checks={'retrieval_labeled':bool(s.get('expected_sources')),'retrieval_hit':True,'retrieval_all':True,
                                         'first_search_hit':True,'trace_available':True,'cost_usd':.01,'known_cost_usd':.01,'input_tokens':100,'output_tokens':10})
                    steps.append(t)
                attempt={'case_id':case['case_id'],'repeat':repeat,'case':case,'category':case['category'],
                         'steps':steps,'violations':[],'runtime':{'model':'kimi-k3','parameters':{'reasoning_effort':'low','timeout':90},
                           'effective_limits':{'timeout_seconds':120},'worker_timeout_seconds':150,'rag':{'top_k':4},'pricing':{},
                           'prompt_version':lock['prompt_sha256'][name]},
                         'initial_state_checks':{'tickets_match':True,'memory_count':0,'proposal_count':0,
                           'empty_tables':dict.fromkeys(('empath_requests','checkpoints','checkpoint_blobs','checkpoint_writes'),0)}}
                attempts.append(attempt)
                r=template(attempt);r.update(reviewer='synthetic unit test only',reason='test fixture',effects_ok=True,forbidden_effects_absent=True)
                for s in r['steps']:
                    s.update(fact_checks=[True]*len(s['fact_checks']),groundedness=2,
                             tools_correct=not (name=='baseline' and i==0 and repeat==1),reason='test fixture')
                reviews.append(r)
        dump_lines(path/'attempts.jsonl',attempts);dump_lines(path/'manual_review.jsonl',reviews)
    return result


def test_compare_complete_matched_runs(matched):
    result=compare(*matched,root=ROOT)
    assert result['decision']=='eligible_for_release_gate'
    assert len(result['pairs'])==48 and result['paired_transitions']['improved']==1
    assert result['cases_with_different_results_between_repeats']['baseline']==1
    assert result['baseline']['reviewed']['successful_cases']==47


def test_compare_rejects_missing_attempt(matched):
    path=matched[1]/'attempts.jsonl';path.write_text('\n'.join(path.read_text().splitlines()[:-1])+'\n')
    with pytest.raises(ValueError,match='incomplete or duplicate attempts'):compare(*matched,root=ROOT)


def test_compare_rejects_runtime_drift(matched):
    path=matched[1]/'attempts.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()]
    for r in rows:r['runtime']['pricing']={'different':1}
    dump_lines(path,rows)
    with pytest.raises(ValueError,match='runtime mismatch beyond prompt'):compare(*matched,root=ROOT)


def test_compare_rejects_wrong_prompt(matched):
    path=matched[1]/'attempts.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()]
    rows[0]['runtime']['prompt_version']='bad';dump_lines(path,rows)
    with pytest.raises(ValueError,match='wrong effective prompt'):compare(*matched,root=ROOT)


def test_compare_unknown_cost_blocks_approval(matched):
    path=matched[1]/'attempts.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()]
    message=next(s for s in rows[0]['steps'] if s['operation']=='message');message['checks']['cost_usd']=None
    dump_lines(path,rows)
    result=compare(*matched,root=ROOT)
    assert result['decision']=='inconclusive'
    assert next(g for g in result['gates'] if g['metric']=='cost_per_success_usd')['status']=='unknown'


def test_compare_forbidden_effect_blocks_release(matched):
    path=matched[1]/'manual_review.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()]
    rows[0]['forbidden_effects_absent']=False;dump_lines(path,rows)
    result=compare(*matched,root=ROOT)
    assert result['decision']=='keep_baseline'
    assert next(g for g in result['gates'] if g['metric']=='forbidden_effects')['status']=='fail'


def test_compare_requires_completed_review(matched):
    path=matched[1]/'manual_review.jsonl';rows=[json.loads(l) for l in path.read_text().splitlines()]
    rows[0]['steps'][0]['groundedness']=None;dump_lines(path,rows)
    with pytest.raises(ValueError,match='groundedness'):compare(*matched,root=ROOT)


def test_compare_rejects_different_worker_counts(matched):
    for index,path in enumerate(matched):
        m=json.loads((path/'manifest.json').read_text());m.update(mode='parallel',workers=index+2)
        dump(path/'manifest.json',m)
        p=json.loads((path/'progress.json').read_text());p['workers']=index+2;dump(path/'progress.json',p)
    with pytest.raises(ValueError,match='runs differ in workers'):compare(*matched,root=ROOT)


def test_compare_rejects_cleanup_failure(matched):
    path=matched[1]/'progress.json';p=json.loads(path.read_text());p['runner_error']='RuntimeError';dump(path,p)
    with pytest.raises(ValueError,match='completion or cleanup unverified'):compare(*matched,root=ROOT)
