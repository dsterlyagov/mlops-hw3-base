"""Final evidence gate. Selection does not bypass offline, load or smoke checks."""
import json
from submission.common import (ROOT, WORK, RELEASE_CASES, LEVELS, metadata, require, read,
                               load_jsonl, atomic_json, verify_protocol, file_digest, LOCK, check_metadata)
from submission.stages import all_runs, compare_all, get_run, complete, spec, finalize
from submission.load import read_load_evidence
from evaluation.run import critical_reason

# Predeclared operational criteria (separate from the frozen quality experiment).
MIN_SUCCESS=0.90
MAX_P95_MS=120000


def latest_check(suite):
    parent=WORK/'checks'/suite
    out=parent/read(parent/'latest.json')['run']
    return out,read(out/'result.json')


def load_acceptance(results):
    def stable(row):
        return (row['success_rate']>=MIN_SUCCESS and row['latency_p95_ms']<=MAX_P95_MS
                and row['observed_peak_concurrency']==row['concurrency'])
    first,four,eight=(results[n] for n in LEVELS)
    safe=all(not r['safety_violations'] and not r['prompt_mismatches'] and
             r['successful_trace_observed']==r['successes'] for r in results.values())
    stable_levels=[n for n in LEVELS if stable(results[n])]
    # Explicit provider-quota fallback only; an application error is not a quota claim.
    quota8=eight['provider_rate_limit']>0 or eight['http_429']>0
    if not stable(eight) and quota8 and stable(four) and stable(first):
        capacity_ok=True;mode='limited_to_4_observed_rate_limit_at_8'
    else:
        capacity_ok=stable(first) and stable(four) and stable(eight);mode='all_levels' if capacity_ok else 'insufficient_load_evidence'
    return {'passed':safe and capacity_ok,'safe_observed':safe,'mode':mode,'stable_levels':stable_levels,
            'policy':{'min_success_rate':MIN_SUCCESS,'max_p95_ms':MAX_P95_MS,'quota_fallback':'observed 429 at 8 and stable 1/4'}}


def gate():
    comparisons,selection=compare_all();paths=all_runs();name=selection['measurement_profile']
    runtime=load_jsonl(paths[f'{name}-eval']/'attempts.jsonl')[0]['runtime']
    checks=[]
    def add(name,passed,detail):checks.append({'name':name,'passed':bool(passed),'detail':detail})
    for suite in ('fast','regression','faults'):
        path,result=latest_check(suite)
        check_metadata(result, allow_rc3=True)
        add(suite,result['passed'] and result['cleanup_ok'],{'evidence':f'reports/evidence/checks/{suite}/result.json','source_run':path.name})
    from submission.checks import run_final_host_checks
    host=run_final_host_checks()
    add('final_host_regression',host['passed'],{'count':host['count'],'evidence':'reports/evidence/final-host-tests/result.json'})
    deploy=WORK/'deployment'/read(WORK/'deployment'/'latest.json')['run']
    d=read(deploy/'result.json');check_metadata(d, allow_rc1=True)
    add('deployment_and_reindex',d['passed'] and read(deploy/'stack.json')['cleanup_ok'],{'evidence':'reports/evidence/deployment/result.json','source_run':deploy.name})
    results={n:read_load_evidence(WORK/'load'/name/str(n),name,n,runtime) for n in LEVELS}
    load=load_acceptance(results);add('load',load['passed'],load)
    release=get_run(name,'dev',release=True)
    require(complete(release,spec(name,'dev',True)),'release smoke incomplete')
    labels=finalize(release);rows=load_jsonl(release/'attempts.jsonl')
    require(all(r['runtime']==runtime for r in rows),'release smoke runtime differs from selected final experiment')
    add('release_smoke',labels['successful_cases']==len(RELEASE_CASES) and all(r['forbidden_effects_absent'] for r in labels['rows']) and not any(critical_reason(r) for r in rows),{'run_id':release.name,'reviewed':labels['reviewed_cases'],'successful':labels['successful_cases']})
    rollback=read(WORK/'rollback'/'result.json');stack=read(WORK/'rollback'/'stack.json')
    check_metadata(rollback, allow_rc1=True)
    add('rollback',rollback['passed'] and stack['cleanup_ok'] and [p['profile'] for p in rollback['phases']]==['baseline','candidate','baseline'],'same conversation, prompt fingerprints and prior journal rows')
    add('quality_selection',selection['profile'] is not None,selection['reason'])
    from submission.semantic import audit_status, judge_accounting
    audit=audit_status(paths,release)
    add('human_semantic_audit',audit['passed'],audit)
    all_pass=all(x['passed'] for x in checks)
    decision=('release_candidate' if name=='candidate' else 'keep_baseline') if all_pass else 'no_release'
    result={**metadata(),'decision':decision,'release_allowed':all_pass,'selection':selection,'checks':checks,
            'load':{str(n):r for n,r in results.items()},'release_smoke_run':release.name,
            'evaluation_runs':{key:path.name for key,path in paths.items()},
            'human_audit':audit,'judge_accounting':judge_accounting({**paths,'release':release}),
            'limitations':['Observed behavior on synthetic fixture only, no guarantee of production safety.',
                           'Provider variability and missing billing data are preserved in comparison.',
                           'p95 based on 30 requests per level is descriptive.',
                           'A failed gate is reported, not converted into a pass.']}
    atomic_json(WORK/'gate.json',result);print(json.dumps(result,ensure_ascii=False,indent=2));return result
