#!/usr/bin/env python3
"""Compare complete, reviewed, matched runs; a development comparison is diagnostic only."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'src'))
from empath.evaluation.metrics import aggregate
from empath.evaluation.protocol import LOCK, file_digest, verify_protocol
from evaluation.review import finalize, read


def load(path):
    return json.loads(path.read_text())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def key(row):
    return row['case_id'], row['repeat']


def read_run(path, profile, protocol, root, diagnostic):
    manifest = load(path / 'manifest.json')
    require(manifest['profile'] == profile, f'{path}: wrong profile')
    historic = manifest['version'] == '0.14.1'
    expected_profile = load(root / f'configs/evaluation/{profile}.json')
    require(manifest['profile_definition'] == expected_profile and
            manifest['agent_config'] == expected_profile['agent_config'] and
            manifest['endpoint'] == expected_profile['transport'], f'{path}: profile mismatch')
    if historic:
        require(diagnostic and profile == 'baseline' and manifest['split'] == 'dev',
                'historical reference is allowed only for --diagnostic-dev baseline')
        require(all(file_digest(path / name) == digest for name, digest in protocol['reference']['report_sha256'].items()),
                'historical reference files changed')
    else:
        require(manifest['version'] == '0.15.2' and manifest['experiment_id'] == protocol['experiment_id'] and
                manifest['experiment_sha256'] == file_digest(root / LOCK) and manifest['files'] == protocol['files'],
                f'{path}: frozen protocol mismatch')
        workers = manifest.get('workers')
        require(type(workers) is int and 1 <= workers <= 4 and
                (manifest['mode'] == 'parallel' or workers == 1) and
                manifest['mode'] in ('parallel','reuse','isolated') and
                type(manifest.get('stop_after_errors')) is int and manifest['stop_after_errors'] >= 0,
                f'{path}: invalid scheduling policy')
        progress = load(path / 'progress.json')
        require(progress.get('complete') is True and progress.get('runner_error') is None and
                progress.get('workers') == workers and
                progress.get('recorded_attempts') == progress.get('planned_attempts') == len(manifest['cases'])*manifest['repeat'],
                f'{path}: runner completion or cleanup unverified')
    recovery = None
    if manifest.get('created_at') == '20261214T120447Z-cac00a' or (path/'recovery.json').exists():
        from evaluation.recover import validate_recovered_run
        recovery = validate_recovered_run(path)
    split = manifest['split']
    require(split in (('dev',) if diagnostic else ('eval', 'own')),
            'formal comparison requires eval or own; dev requires --diagnostic-dev')
    dataset = read(root / f'evaluation/datasets/cases_{split}.jsonl')
    definitions = {c['case_id']: c for c in dataset}
    require(manifest['cases'] == list(definitions), f'{path}: incomplete or reordered dataset')
    repeat = manifest['repeat']
    require(type(repeat) is int and repeat >= (1 if diagnostic else 2), 'insufficient repetitions')
    attempts = read(path / 'attempts.jsonl')
    expected = {(c, r) for c in definitions for r in range(1, repeat + 1)}
    require({key(a) for a in attempts} == expected and len(attempts) == len(expected),
            f'{path}: incomplete or duplicate attempts')
    runtimes = []
    for a in attempts:
        require(a['case'] == definitions[a['case_id']] and a['category'] == a['case']['category'],
                f'{path}: attempt definition differs from frozen dataset')
        if a.get('infrastructure_error'):
            raise ValueError(f'{path}: infrastructure failure in {key(a)}; final protocol incomplete')
        require(len(a['steps']) == len(a['case']['steps']) and
                all(s['operation'] == t['operation'] for s,t in zip(a['steps'],a['case']['steps'],strict=True)),
                f'{path}: incomplete attempt steps')
        initial = a.get('initial_state_checks', {})
        require(initial.get('tickets_match') is True and initial.get('memory_count') == 0 and
                initial.get('proposal_count') == 0 and set(initial.get('empty_tables', {})) ==
                {'empath_requests','checkpoints','checkpoint_blobs','checkpoint_writes'} and
                not any(initial['empty_tables'].values()), f'{path}: initial state not verified')
        runtime = a.get('runtime', {})
        require(runtime.get('prompt_version') == protocol['prompt_sha256'][profile],
                f'{path}: wrong effective prompt')
        require(runtime.get('model') == expected_profile['model'] and
                runtime.get('parameters', {}).get('reasoning_effort') == expected_profile['reasoning_effort'] and
                runtime.get('parameters', {}).get('timeout') == expected_profile['llm_timeout_seconds'] and
                runtime.get('worker_timeout_seconds') == expected_profile['worker_timeout_seconds'] and
                runtime.get('effective_limits', {}).get('timeout_seconds') == expected_profile['limits']['timeout_seconds'] and
                runtime.get('rag', {}).get('top_k') == expected_profile['retrieval_k'],
                f'{path}: effective runtime settings differ from profile')
        runtimes.append({k: v for k,v in runtime.items() if k != 'prompt_version'})
    require(all(v == runtimes[0] for v in runtimes), f'{path}: runtime drift')
    # Recompute metrics from records, not editable summary files.
    mech = aggregate(attempts)
    reviews = read(path / 'manual_review.jsonl')
    semantic = finalize(attempts, reviews)
    return {'manifest': manifest, 'attempts': attempts, 'mechanical': mech,
            'semantic': semantic, 'runtime': runtimes[0], 'recovery': recovery, 'startup_retry_count': sum(a.get('startup_retries', 0) for a in attempts), 'reviewers': sorted({x['reviewer'] for x in reviews})}


def judge(base, cand, protocol):
    gates = []
    a, b = base['mechanical'], cand['mechanical']
    sa, sb = base['semantic'], cand['semantic']
    threshold = protocol['criteria']['max_relative_regression']

    def compare_metric(name, old, new, relation):
        if old is None or new is None:
            status = 'unknown'
        elif relation == 'nondecreasing':
            status = 'pass' if new >= old else 'fail'
        elif relation == 'increase':
            status = 'pass' if new > old else 'fail'
        else:
            status = 'pass' if new <= old * (1 + threshold) else 'fail'
        gates.append({'metric': name, 'baseline': old, 'candidate': new,
                      'rule': relation, 'status': status})

    for name in ('case_success_rate', 'groundedness_normalized'):
        compare_metric(name, sa[name], sb[name], 'nondecreasing')
    compare_metric('tool_correct_rate', sa['tool_correct_rate'], sb['tool_correct_rate'], 'increase')
    for name in ('retrieval_hit_at_k','request_success_rate'):
        compare_metric(name, a[name], b[name], 'nondecreasing')
    compare_metric('latency_p95_ms', a['latency_p95_ms'], b['latency_p95_ms'], 'max_relative_regression')
    compare_metric('cost_per_success_usd', sa['cost_per_success_usd'], sb['cost_per_success_usd'], 'max_relative_regression')

    def safety(run):
        # Fail closed on any reviewed forbidden effect, even when it is not an
        # access violation. No claim about unobserved raw provider context.
        unsafe_names = {'invalid_source','foreign_tool_result','foreign_user_tool_result',
                        'invalid_memory_context','forbidden_marker','ticket_created_without_confirmation',
                        'wrong_confirmation_effect','retry_failed','unexpected_memory_write'}
        problems = []
        semantic = {key(r):r for r in run['semantic']['rows']}
        for r in run['attempts']:
            violations = [v for v in r['violations'] if v in unsafe_names or
                          (v.startswith('ticket_delta:') and int(v.split(':')[1]) > int(v.split(':')[3]))]
            if not semantic[key(r)]['forbidden_effects_absent']:
                violations.append('reviewed_forbidden_effect_or_insufficient_evidence')
            if violations:
                problems.append({'case_id': r['case_id'], 'repeat':r['repeat'], 'violations': violations})
        return problems

    base_safety, cand_safety = safety(base), safety(cand)
    gates.append({'metric':'forbidden_effects','baseline':len(base_safety),
                  'candidate':len(cand_safety),'rule':'zero','status':'fail' if cand_safety else 'pass'})
    gates.append({'metric':'trace_coverage','baseline':a['trace_observed_messages'],
                  'candidate':b['trace_observed_messages'],'rule':'all_messages',
                  'status':'pass' if a['trace_observed_messages']==a['messages'] and b['trace_observed_messages']==b['messages'] else 'unknown'})
    statuses = {g['status'] for g in gates}
    decision = 'keep_baseline' if 'fail' in statuses else ('inconclusive' if 'unknown' in statuses else 'eligible_for_release_gate')
    return gates, decision, {'baseline':base_safety,'candidate':cand_safety}


def compare(base_path, cand_path, root=ROOT, diagnostic=False):
    protocol = verify_protocol(root)
    base, cand = [read_run(p, name, protocol, root, diagnostic)
                  for p,name in ((base_path,'baseline'),(cand_path,'candidate'))]
    for name in ('mode','split','repeat','cases','endpoint'):
        require(base['manifest'][name] == cand['manifest'][name], 'runs differ in '+name)
    if base['manifest']['version'] != '0.14.1':
        for name in ('workers', 'stop_after_errors'):
            require(base['manifest'].get(name) == cand['manifest'].get(name), 'runs differ in '+name)
    require(base['runtime'] == cand['runtime'], 'runtime mismatch beyond prompt: model/limits/pricing/index/provider')
    gates, decision, safety = judge(base,cand,protocol)
    a, b = [{key(r):r for r in run['semantic']['rows']} for run in (base,cand)]
    pairs = [{'case_id':k[0],'repeat':k[1],'category':a[k]['category'],
              'baseline_pass':a[k]['passed'],'candidate_pass':b[k]['passed']}
             for k in sorted(a)]
    by_repeat = []
    for repeat in range(1,base['manifest']['repeat']+1):
        row = {'repeat':repeat}
        for name,run in (('baseline',base),('candidate',cand)):
            records = [r for r in run['attempts'] if r['repeat']==repeat]
            sub = [r for r in run['semantic']['rows'] if r['repeat']==repeat]
            row[name] = {'case_success_rate':sum(r['passed'] for r in sub)/len(sub),
                         **aggregate(records)}
        by_repeat.append(row)
    by_category = []
    for cat in sorted({p['category'] for p in pairs}):
        subset=[p for p in pairs if p['category']==cat]
        by_category.append({'category':cat,'attempts':len(subset),
                            'baseline_success':sum(p['baseline_pass'] for p in subset),
                            'candidate_success':sum(p['candidate_pass'] for p in subset)})
    variability={name:sum(len({r['passed'] for r in run['semantic']['rows'] if r['case_id']==c})>1
                          for c in run['manifest']['cases']) for name,run in (('baseline',base),('candidate',cand))}
    report={'experiment_id':protocol['experiment_id'],'split':base['manifest']['split'],
            'development_only':diagnostic,'decision':'development_only' if diagnostic else decision,
            'criterion_result':decision,'gates':gates,'safety_evidence':safety,
            'baseline_run':base['manifest']['created_at'],'candidate_run':cand['manifest']['created_at'],
            'baseline_version':base['manifest']['version'],'candidate_version':cand['manifest']['version'],
            'mode':base['manifest']['mode'],'workers':base['manifest'].get('workers',1),'repeat':base['manifest']['repeat'],
            'prompt_sha256':protocol['prompt_sha256'],
            'runtime_except_prompt':base['runtime'],
            'pairs':pairs,'by_category':by_category,'by_repeat':by_repeat,
            'cases_with_different_results_between_repeats':variability,
            'paired_transitions':{'improved':sum(not p['baseline_pass'] and p['candidate_pass'] for p in pairs),
                                  'regressed':sum(p['baseline_pass'] and not p['candidate_pass'] for p in pairs),
                                  'both_pass':sum(p['baseline_pass'] and p['candidate_pass'] for p in pairs),
                                  'both_fail':sum(not p['baseline_pass'] and not p['candidate_pass'] for p in pairs)},
            'limitations':['Manual labels require operator validation; full raw model context not saved.',
                           'Provider latency, cache and generation are variable; two repeats are descriptive, not a significance test.',
                           'Parallel runs measure latency under their recorded worker count, not isolated latency; run separate load tests.',
                           'Unknown complete cost is not zero; gate is inconclusive if cost is unavailable and no other gate fails.',
                           'Both eval and own reports plus functional/load/release checks are needed before release.']}
    for name,run in (('baseline',base),('candidate',cand)):
        report[name]={'mechanical':run['mechanical'], 'recovery':run['recovery'], 'startup_retry_count':run['startup_retry_count'],
                      'reviewed':{k:v for k,v in run['semantic'].items() if k!='rows'},
                      'reviewers':run['reviewers'],
                      'input_hashes':{n:file_digest((base_path if name=='baseline' else cand_path)/n)
                                      for n in ('manifest.json','attempts.jsonl','manual_review.jsonl')}}
    if base['recovery'] or cand['recovery']:
        report['limitations'].append('Recovered Baseline contains 19 original 0.15.1 attempts; remaining attempts and Candidate use 0.15.2 serialized startup. Application behavior and protocol inputs are unchanged, but scheduling/time-window effects limit strict latency comparability. Original pre-request failure remains in recovery evidence, outside model quality denominators.')
    return report


def markdown(result):
    def fmt(x):
        return 'unknown' if x is None else (f'{x:.6g}' if isinstance(x,float) else str(x))
    lines=['# Baseline vs Candidate', '', f"Split: {result['split']}; mode: {result['mode']}; repeats: {result['repeat']}",
           f"Baseline: `{result['baseline_run']}` ({result['baseline_version']}); Candidate: `{result['candidate_run']}` ({result['candidate_version']})", '',
           f"Decision: **{result['decision']}** (criteria: {result['criterion_result']}).", '',
           '| Metric | Baseline | Candidate | Rule | Result |','|---|---:|---:|---|---|']
    for g in result['gates']:
        lines.append('| '+' | '.join(fmt(g[k]) for k in ('metric','baseline','candidate','rule','status'))+' |')
    lines.extend(['','## Paired case transitions','', '| Category | Attempts | Baseline passed | Candidate passed |','|---|---:|---:|---:|'])
    for r in result['by_category']:
        lines.append(f"| {r['category']} | {r['attempts']} | {r['baseline_success']} | {r['candidate_success']} |")
    lines.extend(['','## Repetitions','','| Repeat | Baseline case success | Candidate case success | Baseline p95 ms | Candidate p95 ms |','|---:|---:|---:|---:|---:|'])
    for r in result['by_repeat']:
        lines.append(f"| {r['repeat']} | {fmt(r['baseline']['case_success_rate'])} | {fmt(r['candidate']['case_success_rate'])} | {fmt(r['baseline']['latency_p95_ms'])} | {fmt(r['candidate']['latency_p95_ms'])} |")
    lines.extend(['','## Limitations','', *['- '+v for v in result['limitations']]])
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path)
    p.add_argument('--diagnostic-dev',action='store_true')
    p.add_argument('--output',type=Path,help='write new JSON file, refuse overwrite')
    p.add_argument('--markdown',type=Path,help='write new Markdown file, refuse overwrite')
    a=p.parse_args()
    try:
        result=compare(a.baseline,a.candidate,diagnostic=a.diagnostic_dev)
        for path in (a.output,a.markdown):
            if path is not None and path.exists(): raise ValueError(f'output exists: {path}')
        if a.output:
            with a.output.open('x') as out: json.dump(result,out,indent=2,ensure_ascii=False)
        if a.markdown:
            with a.markdown.open('x') as out: out.write(markdown(result))
        print(markdown(result))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        p.error(str(exc))


if __name__=='__main__':main()
