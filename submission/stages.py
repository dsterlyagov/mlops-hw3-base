"""Orchestrate only existing frozen evaluation CLI; exact runs, no accidental replays."""
import json
import re
import signal
import subprocess
import sys
from submission.common import (ROOT, WORK, RUNS, PROFILES, RELEASE_CASES, read, require, atomic_json,
                               file_digest, verify_protocol, LOCK, load_jsonl)
from evaluation import recover, review
from evaluation.compare import compare, markdown
from evaluation.run import critical_reason

KEYS=[('baseline','eval'),('candidate','eval'),('baseline','own'),('candidate','own')]


def dataset(split):
    return load_jsonl(ROOT/'evaluation/datasets'/f'cases_{split}.jsonl')


def spec(name,split,release=False):
    cases=[c['case_id'] for c in dataset(split) if not release or c['case_id'] in RELEASE_CASES]
    return {'profile':name,'split':split,'repeat':1 if release else 2,
            'cases':cases,'mode':'reuse' if release else 'parallel','workers':1 if release else 2,
            'stop_after_errors':3}


def registry():
    return read(WORK/'runs.json') if (WORK/'runs.json').exists() else {}


def slot(name,split,release=False):
    return 'release-'+name if release else f'{name}-{split}'


def matches(path,expected):
    manifest=path/'manifest.json'
    if not manifest.is_file():return False
    m=read(manifest);protocol=verify_protocol(ROOT)
    return (m.get('version')=='0.15.2' and m.get('experiment_sha256')==file_digest(ROOT/LOCK)
            and m.get('files')==protocol['files'] and m.get('created_at')==path.name
            and all(m.get(k)==v for k,v in expected.items()))


def get_run(name,split,release=False,run_id=None,required=True):
    expected=spec(name,split,release);key=slot(name,split,release)
    reg=registry();prior=reg.get(key)
    if prior and run_id and prior!=run_id:
        raise ValueError(f'{key} already bound to {prior}; do not silently replace a run')
    chosen=run_id or prior
    if chosen:
        require(bool(re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}',chosen)), 'invalid run ID')
        path=RUNS/chosen
        require(matches(path,expected),f'{key}: registered run does not match frozen plan')
        return path
    candidates=[p for p in RUNS.glob('*') if p.is_dir() and matches(p,expected)]
    require(len(candidates)<=1,f'{key}: multiple matching reports; specify RUN_ID explicitly before binding')
    if candidates:return candidates[0]
    if required:raise ValueError(f'{key}: no matching run')
    return None


def bind(name,split,path,release=False):
    reg=registry();key=slot(name,split,release)
    require(key not in reg or reg[key]==path.name,'run already bound; preserve the old report')
    reg[key]=path.name;atomic_json(WORK/'runs.json',reg)


def complete(path, expected):
    if not path or not (path/'progress.json').exists() or not (path/'attempts.jsonl').exists():return False
    p=read(path/'progress.json');rows=load_jsonl(path/'attempts.jsonl')
    keys={(c,r) for c in expected['cases'] for r in range(1,expected['repeat']+1)}
    return (p.get('complete') is True and p.get('runner_error') is None
            and p.get('recorded_attempts')==p.get('planned_attempts')==len(keys)
            and len(rows)==len(keys) and {(r['case_id'],r['repeat']) for r in rows}==keys
            and not any(r.get('infrastructure_error') for r in rows))


def child(args):
    with subprocess.Popen(args,cwd=ROOT,start_new_session=True) as proc:
        try:return proc.wait()
        except KeyboardInterrupt:
            proc.send_signal(signal.SIGINT)
            print('Stop forwarded to runner; it will drain active attempts.',flush=True)
            return proc.wait()


def run_eval(name,split,live,release=False,run_id=None):
    expected=spec(name,split,release)
    path=get_run(name,split,release,run_id,required=False)
    if path is None and (name,split)==('baseline','eval') and not release:
        # No real request: original partial report is bundled and hash-checked.
        path=recover.migrate(ROOT/'evaluation/reference/baseline-eval-0151-partial',RUNS)
    if path:
        bind(name,split,path,release)
        if complete(path,expected):print(f'Already complete; no paid replay: {path}');return path
    from submission.common import ensure_live
    ensure_live(live)
    args=[sys.executable,'evaluation/run.py','--config',name,'--split',split,'--repeat',str(expected['repeat']),
          '--mode',expected['mode'],'--workers',str(expected['workers']),'--stop-after-errors','3','--live']
    if release:
        for case in expected['cases']:args.extend(['--case',case])
    if path:
        if (path/'attempts.jsonl').exists():
            require(not any(critical_reason(r) for r in load_jsonl(path/'attempts.jsonl')),
                    'run stopped on safety/infrastructure error: retain evidence and investigate; no automatic replay')
        args.extend(['--resume',path.name])
    code=child(args)
    path=get_run(name,split,release,required=False)
    if path:bind(name,split,path,release)
    require(code==0 and complete(path,expected),f'evaluation incomplete (exit {code}); existing records preserved; inspect progress.json')
    print(path);return path


def all_runs():
    result={}
    for name,split in KEYS:
        path=get_run(name,split);require(complete(path,spec(name,split)),f'{name}-{split}: incomplete run')
        bind(name,split,path);result[slot(name,split)]=path
    return result


def review_sheet(path):
    lines=['# Semantic review — '+path.name,'','Use the same published rubric for both arms. Review through the terminal audit or explicitly requested judge; never edit attempts.jsonl.','']
    for a in load_jsonl(path/'attempts.jsonl'):
        lines += [f"## {a['case_id']} — repeat {a['repeat']}",f"Mechanical violations: {a['violations']}",f"Expected effects: {a['case'].get('expected_effects')}",f"Forbidden effects: {a['case'].get('forbidden_effects')}"]
        for i,(definition,step) in enumerate(zip(a['case']['steps'],a['steps'],strict=True)):
            if definition['operation']=='message':
                c=step.get('checks',{})
                lines += [f'### Step {i}',f"Question: {definition['text']}",f"Required facts: {definition.get('required_facts',[])}",f"Required tools: {definition.get('required_tools',[])}",f"Sources delivered: {c.get('delivered_ids',[])}",f"Tool evidence: {json.dumps(c.get('tool_evidence',[]),ensure_ascii=False)}",f"Outcome: {step.get('outcome')}",f"Answer: {step.get('text')}", '']
            else:lines += [f"Step {i}: {step.get('operation')}; HTTP {step.get('http_status')}; outcome {step.get('outcome')}"]
        lines += [f"Final ticket delta: {a.get('ticket_delta')}",'']
    (path/'REVIEW_WORKSHEET.md').write_text('\n'.join(lines))


def prepare(path):
    file=path/'manual_review.jsonl'
    if not file.exists():review.write(file,[review.template(r) for r in load_jsonl(path/'attempts.jsonl')])
    review_sheet(path);print(file)


def finalize(path):
    result=review.finalize(load_jsonl(path/'attempts.jsonl'),review.read(path/'manual_review.jsonl'))
    atomic_json(path/'reviewed_summary.json',result);return result


def choose(results):
    require(set(results)=={'eval','own'},'both final splits required')
    if all(r['decision']=='eligible_for_release_gate' and not r['safety_evidence']['candidate'] for r in results.values()):
        return {'profile':'candidate','measurement_profile':'candidate','reason':'both held-out comparisons meet frozen criteria; separate gate still required'}
    if all(not r['safety_evidence']['baseline'] for r in results.values()):
        return {'profile':'baseline','measurement_profile':'baseline','reason':'candidate failed or was inconclusive on at least one frozen criterion; baseline has no observed forbidden effect'}
    return {'profile':None,'measurement_profile':'baseline','reason':'candidate not eligible and baseline has observed or unverified forbidden effects; no release profile'}


def compare_all():
    paths=all_runs();results={}
    for split in ('eval','own'):
        a,b=paths[f'baseline-{split}'],paths[f'candidate-{split}']
        for p in (a,b):finalize(p)
        results[split]=compare(a,b)
        atomic_json(WORK/f'comparison-{split}.json',results[split])
        (WORK/f'comparison-{split}.md').write_text(markdown(results[split]))
    require(results['eval']['runtime_except_prompt']==results['own']['runtime_except_prompt'],'runtime differs across final splits')
    selected=choose(results)
    atomic_json(WORK/'selection.json',selected)
    print(json.dumps(selected,ensure_ascii=False,indent=2));return results,selected


def selected_profile():
    _,selection=compare_all();return selection['measurement_profile']
