"""Submission RC3 sequential, resumable entry points."""
import argparse
import json
import sys
from submission.common import ROOT, WORK, LEVELS, verify_protocol, operation_lock, evaluation_lock, ensure_live, require
from submission import stages, bundled, semantic


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    sub.add_parser('plan')
    c=sub.add_parser('checks');c.add_argument('suite',choices=['fast','regression','faults'])
    sub.add_parser('deployment')
    e=sub.add_parser('eval');e.add_argument('profile',choices=['baseline','candidate']);e.add_argument('split',choices=['eval','own']);e.add_argument('--run-id');e.add_argument('--live',action='store_true')
    r=sub.add_parser('review');r.add_argument('mode',choices=['prepare','finalize']);r.add_argument('--live',action='store_true')
    sub.add_parser('compare')
    l=sub.add_parser('load');l.add_argument('--profile',choices=['auto','baseline','candidate'],default='auto');l.add_argument('--concurrency',type=int,choices=LEVELS,required=True);l.add_argument('--live',action='store_true')
    s=sub.add_parser('release-smoke');s.add_argument('--live',action='store_true');s.add_argument('--run-id')
    r=sub.add_parser('release-review');r.add_argument('--live',action='store_true');r.add_argument('--human',action='store_true')
    h=sub.add_parser('semantic-human');h.add_argument('--run-id',required=True)
    h=sub.add_parser('audit');h.add_argument('--release',action='store_true');h.add_argument('--all',action='store_true')
    i=sub.add_parser('import-evidence');i.add_argument('--source',required=True)
    r=sub.add_parser('rollback');r.add_argument('--live',action='store_true')
    sub.add_parser('gate');sub.add_parser('report');sub.add_parser('package');sub.add_parser('verify-evidence')
    a=p.parse_args()
    try:
        verify_protocol(ROOT)
        with operation_lock():
            bundled.restore_exported();bundled.restore()
        if a.action=='plan':
            rows=[]
            for name,split in stages.KEYS:
                spec=stages.spec(name,split);path=stages.get_run(name,split,required=False)
                count=0
                if path and (path/'attempts.jsonl').exists():
                    from submission.common import load_jsonl
                    count=len(load_jsonl(path/'attempts.jsonl'))
                elif (name,split)==('baseline','eval'):count=19
                rows.append({'profile':name,'split':split,'attempts':len(spec['cases'])*spec['repeat'],'saved':count,'run':path.name if path else None})
            print(json.dumps({'evaluation':rows,'remaining_attempts':sum(x['attempts']-x['saved'] for x in rows),
                              'load':{'levels':LEVELS,'measured_each':30,'warmup_each':3},'release_smoke':4,'rollback_messages':3,'bundled_semantic_labels':144,'human_audit_minimum':12},indent=2));return
        with operation_lock():
            if a.action=='checks':
                from submission.checks import run_checks
                run_checks(a.suite)
            elif a.action=='deployment':
                from submission.deployment import run_deployment
                with evaluation_lock():run_deployment()
            elif a.action=='eval':stages.run_eval(a.profile,a.split,a.live,run_id=a.run_id)
            elif a.action=='review':
                for path in stages.all_runs().values():
                    if a.mode=='prepare':
                        stages.prepare(path);semantic.auto_review(path,a.live)
                    else:stages.finalize(path);print(path/'reviewed_summary.json')
            elif a.action=='compare':
                results,selection=stages.compare_all()
                from submission.quality_report import write_quality
                write_quality(results,selection)
            elif a.action=='load':
                from submission.load import run_load
                ensure_live(a.live);name=stages.selected_profile() if a.profile=='auto' else a.profile
                with evaluation_lock():run_load(name,a.concurrency)
            elif a.action=='release-smoke':
                name=stages.selected_profile();stages.run_eval(name,'dev',a.live,release=True,run_id=a.run_id)
            elif a.action=='release-review':
                name=stages.selected_profile();path=stages.get_run(name,'dev',release=True)
                require(stages.complete(path,stages.spec(name,'dev',True)),'release smoke incomplete');stages.prepare(path)
                if a.human:semantic.human_review_run(path)
                else:semantic.auto_review(path,a.live)
                stages.finalize(path)
            elif a.action=='semantic-human':
                import re
                from submission.common import RUNS
                require(bool(re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}',a.run_id)),'invalid run ID')
                path=RUNS/a.run_id;require((path/'attempts.jsonl').is_file(),'run not found');stages.prepare(path);semantic.human_review_run(path);stages.finalize(path)
            elif a.action=='audit':
                paths=stages.all_runs();release=None
                if a.release:
                    name=stages.selected_profile();release=stages.get_run(name,'dev',release=True)
                    require(stages.complete(release,stages.spec(name,'dev',True)),'release smoke incomplete')
                semantic.human_audit(paths,release,all_cases=a.all)
            elif a.action=='import-evidence':
                from submission.import_evidence import import_work
                import_work(a.source)
            elif a.action=='rollback':
                from submission.rollback import run_rollback
                ensure_live(a.live)
                with evaluation_lock():run_rollback()
            elif a.action=='gate':
                from submission.gate import gate
                gate()
            elif a.action=='report':
                from submission.report import generate
                generate()
            elif a.action=='verify-evidence':
                from submission.report import verify_export
                verify_export()
            elif a.action=='package':
                from submission.report import package
                package()
    except (ValueError,KeyError,OSError,RuntimeError) as exc:
        # Host errors describe file paths and invariant failures, not provider bodies.
        p.exit(2,f'Submission stopped: {type(exc).__name__}: {exc}\n')
    except KeyboardInterrupt:
        p.exit(130,'Stopped by operator; inspect saved evidence.\n')


if __name__=='__main__':main()
