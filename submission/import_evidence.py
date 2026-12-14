"""Optional data-only import from the exact prior RC1. Never import executable code."""
from pathlib import Path
import shutil
import tempfile
from submission.common import ROOT, WORK, RUNS, require, read, check_metadata, load_jsonl, atomic_json, file_digest
from submission import stages
from submission.load import read_load_evidence


def copy_new(source, target):
    require(source.is_dir() and not source.is_symlink(), f'invalid source: {source}')
    require(not any(p.is_symlink() for p in source.rglob('*')), 'symlinks in evidence are not accepted')
    if target.exists():
        print('Existing evidence retained:', target)
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary=Path(tempfile.mkdtemp(prefix='.import-',dir=target.parent))
    try:
        for file in source.rglob('*'):
            if not file.is_file() or any(x.startswith('.') for x in file.relative_to(source).parts):continue
            require(file.suffix in ('.json','.jsonl','.md','.log'), f'unexpected evidence file: {file.name}')
            out=temporary/file.relative_to(source);out.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(file,out)
        temporary.rename(target)
    finally:
        if temporary.exists():shutil.rmtree(temporary)
    return True


def import_work(source):
    """Import only optional already-measured live checks; new host suites are rerun."""
    source=Path(source).expanduser().resolve()
    require(source.is_dir() and source!=ROOT and source!=WORK, 'SOURCE must point to previous checkout or its reports/work')
    old=source/'reports/work' if (source/'reports/work').is_dir() else source
    _,selection=stages.compare_all();paths=stages.all_runs();name=selection['measurement_profile']
    runtime=load_jsonl(paths[f'{name}-eval']/'attempts.jsonl')[0]['runtime']
    imported=[]
    for n in (1,4,8):
        src=old/'load'/name/str(n)
        if not src.exists():continue
        result=read_load_evidence(src,name,n,runtime)
        require(result==read(src/'summary.json'),f'old load summary differs from raw evidence: {n}')
        dst=WORK/'load'/name/str(n)
        if copy_new(src,dst):imported.append(f'load/{name}/{n}')
    src=old/'rollback'
    if src.exists():
        r=read(src/'result.json');stack=read(src/'stack.json');check_metadata(r,allow_rc1=True)
        require(stack.get('cleanup_ok') is True,'old rollback cleanup not verified')
        if r.get('passed'):
            phases=load_jsonl(src/'phases.jsonl')
            require(stack.get('complete') is True and [p['profile'] for p in phases]==['baseline','candidate','baseline'] and all(p.get('passed') for p in phases),'old rollback phase evidence incomplete')
        if copy_new(src,WORK/'rollback'):imported.append('rollback')
    d=old/'deployment';latest=d/'latest.json'
    if latest.is_file():
        import re
        rid=read(latest)['run'];require(bool(re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}',rid)),'invalid deployment run id')
        src=d/rid;r=read(src/'result.json');stack=read(src/'stack.json');check_metadata(r,allow_rc1=True)
        require(stack.get('cleanup_ok') is True,'old deployment cleanup not verified')
        if r.get('passed'):require(stack.get('complete') and read(src/'index.json')['passed'] and all(read(src/'health.json').values()),'old deployment evidence incomplete')
        dst=WORK/'deployment'/rid
        if copy_new(src,dst):
            if not (WORK/'deployment/latest.json').exists():atomic_json(WORK/'deployment/latest.json',{'run':rid})
            imported.append('deployment/'+rid)
    # A release run, if actually completed, can also be copied from a checkout.
    old_runs=source/'evaluation/reports'
    if old_runs.is_dir():
        expected=stages.spec(name,'dev',True)
        candidates=[p for p in old_runs.iterdir() if p.is_dir() and stages.matches(p,expected) and stages.complete(p,expected)]
        require(len(candidates)<=1,'multiple old release runs: import a single designated run manually as evidence')
        if candidates and stages.get_run(name,'dev',release=True,required=False) is None:
            p=candidates[0]
            require(all(a['runtime']==runtime for a in load_jsonl(p/'attempts.jsonl')),'old release runtime mismatch')
            if copy_new(p,RUNS/p.name):imported.append('release/'+p.name)
    print('Imported evidence only:',imported or 'none; no files overwritten')
    return imported
