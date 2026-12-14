"""Real provider, same synthetic conversation and database across two app recreations."""
import json
from uuid import uuid4
from submission.common import (WORK, metadata, atomic_json, append_record, new_dir, require, profile,
                               checked_runtime, isolated_stack, empty_state)

JOURNAL_SCRIPT=r'''
import json,sys,httpx
from empath.evaluation.worker import headers
with httpx.Client(base_url='http://127.0.0.1:8000',headers=headers('alice'),timeout=10,trust_env=False) as c:
    rows=[]
    for rid in json.load(sys.stdin):
        r=c.get('/requests/'+rid);d=r.json() if r.is_success else {}
        rows.append({'request_id':rid,'http_status':r.status_code,'status':d.get('status'),'conversation_id':(d.get('result') or {}).get('conversation_id')})
print(json.dumps({'rows':rows}))
'''


def run_rollback():
    out=WORK/'rollback'
    if out.exists():
        if (out/'result.json').exists() and (out/'stack.json').exists() and json.loads((out/'stack.json').read_text()).get('cleanup_ok'):
            print('Rollback evidence already exists:',out);return out
        raise ValueError('partial rollback exists; preserve and inspect before explicitly retrying')
    out.mkdir(parents=True,mode=0o700)
    marker='ROLLBACK-'+uuid4().hex[:10].upper()
    result={**metadata(),'passed':False,'marker':marker,'phases':[]}
    atomic_json(out/'result.json',result)
    try:
        with isolated_stack('baseline',out) as stack:
            state=empty_state(); requests=[]; cid=None
            before_tickets=stack.snapshot()
            for i,name in enumerate(('baseline','candidate','baseline')):
                if i:
                    stack.env['EVAL_AGENT_CONFIG']=profile(name)['agent_config']
                    stack.run('up','-d','--no-deps','--force-recreate','--wait','--wait-timeout','180','--no-build','empath')
                runtime=checked_runtime(stack,name)
                prior=stack.run('exec','-T','empath','python','-c',JOURNAL_SCRIPT,data=requests,capture=True)['rows']
                prior_ok=all(r['http_status']==200 and r['status']=='completed' and r['conversation_id']==cid for r in prior)
                prompt=(f'Запомни для текущего диалога мой проверочный код {marker}. Повтори только этот код.' if not i else 'Какой проверочный код я назвал в начале этого диалога? Повтори только код.')
                payload=stack.worker({'operation':'message','user_id':'alice','session':'rollback','text':prompt},state)
                step=payload['result'];state=payload['state']
                if not i:cid=step['conversation_id']
                versions={s['attributes'].get('prompt.version') for s in step.get('spans',[]) if s['name']=='llm.call'}
                passed=prior_ok and step['outcome']=='completed' and step['conversation_id']==cid and marker in (step['text'] or '') and versions=={runtime['prompt_version']}
                if step.get('request_id'):requests.append(step['request_id'])
                record={'phase':i+1,'profile':name,'runtime':runtime,'prior_journal':prior,'prompt':prompt,'step':step,'observed_prompt_versions':sorted(v for v in versions if v),'passed':passed}
                append_record(out/'phases.jsonl',record)
                result['phases'].append({'profile':name,'passed':passed,'request_id':step.get('request_id'),'conversation_id':step['conversation_id']})
                atomic_json(out/'result.json',result)
                require(passed,'rollback phase failed; no repeated paid requests')
            final=stack.run('exec','-T','empath','python','-c',JOURNAL_SCRIPT,data=requests,capture=True)['rows']
            result['final_journal']=final;result['tickets_unchanged']=before_tickets==stack.snapshot()
            result['passed']=len(final)==3 and all(r['status']=='completed' and r['conversation_id']==cid for r in final) and result['tickets_unchanged']
    except BaseException as exc:
        result['passed']=False;result['error_type']=type(exc).__name__;raise
    finally:atomic_json(out/'result.json',result)
    print(out/'result.json');require(result['passed'],'rollback evidence failed');return out
