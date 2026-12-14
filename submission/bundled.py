"""Immutable reference runs included in the self-contained submission package."""
import shutil
from submission.common import ROOT, RUNS, require, read, file_digest

REFERENCE=ROOT/'evaluation/reference/final-holdout'


def restore():
    if not REFERENCE.exists():return
    manifest=read(REFERENCE/'REFERENCE_MANIFEST.json')
    for rid,files in manifest['runs'].items():
        source=REFERENCE/rid;target=RUNS/rid
        require(all((source/f).is_file() and file_digest(source/f)==digest for f,digest in files.items()),'bundled reference corrupted: '+rid)
        require(set(files)=={str(f.relative_to(source)) for f in source.rglob('*') if f.is_file()},'unexpected files in bundled reference: '+rid)
        if target.exists():
            # Human review/summary/worksheet may legitimately change. Raw observations may not.
            require(all((target/f).is_file() and file_digest(target/f)==files[f] for f in ('attempts.jsonl','manifest.json','progress.json')),'local raw evidence differs from bundled run: '+rid)
        else:
            RUNS.mkdir(parents=True,exist_ok=True,mode=0o700)
            shutil.copytree(source,target)


def restore_exported():
    """Hydrate local working paths from the curated, checksummed submission.

    The final archive has no .env, local databases, or duplicated work tree.
    Restore only missing directories; never overwrite newer local evidence.
    """
    import re
    from submission.common import WORK, sha_tree, atomic_json
    export=ROOT/'reports/evidence'
    if not (export/'gate.json').is_file():return
    result=read(export/'gate.json')
    name=result['selection']['measurement_profile']
    require(name in ('baseline','candidate'),'invalid archived profile')
    def runid(value):
        require(isinstance(value,str) and re.fullmatch(r'[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}',value),'invalid archived run id')
        return value
    registry={k:runid(v) for k,v in result['evaluation_runs'].items()}
    require(set(registry)=={'baseline-eval','candidate-eval','baseline-own','candidate-own'},'invalid archived run slots')
    registry['release-'+name]=runid(result['release_smoke_run'])
    require(len(set(registry.values()))==len(registry),'duplicate archived runs')
    dirs=[(export/'evaluation'/slot,RUNS/rid) for slot,rid in registry.items()]
    details={c['name']:c['detail'] for c in result['checks']}
    pointers=[]
    for suite in ('fast','regression','faults'):
        rid=runid(details[suite]['source_run']);parent=WORK/'checks'/suite
        dirs.append((export/'checks'/suite,parent/rid));pointers.append((parent/'latest.json',{'run':rid}))
    rid=runid(details['deployment_and_reindex']['source_run']);parent=WORK/'deployment'
    dirs.append((export/'deployment',parent/rid));pointers.append((parent/'latest.json',{'run':rid}))
    dirs.extend((export/'load'/name/str(n),WORK/'load'/name/str(n)) for n in (1,4,8))
    dirs.append((export/'rollback',WORK/'rollback'))
    if (export/'final-host-tests').is_dir():dirs.append((export/'final-host-tests',WORK/'final-host-tests'))
    pointers.append((WORK/'runs.json',registry))
    files=[(export/'human_audit_plan.json',WORK/'human_audit_plan.json')]
    if not (any(not dst.exists() for _,dst in dirs+files) or any(not dst.exists() for dst,_ in pointers)):return
    hashes=read(export/'SHA256SUMS.json')
    require(sha_tree(export)=={**hashes,'SHA256SUMS.json':file_digest(export/'SHA256SUMS.json')},'exported evidence checksum mismatch before restore')
    from submission.import_evidence import copy_new
    for src,dst in dirs:
        if not dst.exists():copy_new(src,dst)
    for dst,data in pointers:
        if not dst.exists():atomic_json(dst,data)
    for src,dst in files:
        if src.is_file() and not dst.exists():dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    print('Restored archived measurements; no Docker or provider calls.')
