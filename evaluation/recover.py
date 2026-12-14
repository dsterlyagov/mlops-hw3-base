#!/usr/bin/env python3
"""One-time migration of the known 0.15.1 pre-request seed failure. No Docker or LLM calls."""
import json
import sys
from pathlib import Path
import shutil
import tempfile
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'src'))
from empath.evaluation.protocol import verify_protocol, file_digest, LOCK
from empath.evaluation.metrics import aggregate
from evaluation.run import critical_reason, atomic_json, load_jsonl

STAMP = '20261214T120447Z-cac00a'
SOURCE_HASHES = {'progress.json': '8d13698ea99427dbcbc0697991bbb21c50f82d344378161ac43342bbaa3acd7d', 'attempts.jsonl': '2d873c7b6806ca85475506f1a8eb52ea132df7e157486384ce2be5529c2b6bf9', 'manifest.json': '85e106cba989f0549a8a18f68401630c590e94f4cfc4cd4e69cba037b0e750cc', 'invocations.jsonl': '64b1078e47aa07d16ddcc79264a76370f03cd3660b08c518968bfee8c3f39325', 'summary.json': '0c7bb5fa1df056074362ed7e7408aa277522a0159515a3c1656465da89ecb20d'}

def migrate(source, reports):
    protocol = verify_protocol(ROOT)
    for name, digest in SOURCE_HASHES.items():
        if file_digest(source/name) != digest:
            raise ValueError('original report hash mismatch: '+name)
    manifest = json.loads((source/'manifest.json').read_text())
    old_path = ROOT/'evaluation/reference/experiment-0151.json'
    old = json.loads(old_path.read_text())
    if manifest['files'] != old['files'] or manifest['experiment_sha256'] != file_digest(old_path):
        raise ValueError('legacy protocol mismatch')
    allowed = {'evaluation/run.py','evaluation/compare.py','evaluation/recover.py','pyproject.toml','uv.lock',
               'compose.yml','compose.evaluation.yml','compose.evaluation.parallel.yml','Makefile'}
    changed = {k for k in old['files'].keys() | protocol['files'].keys() if old['files'].get(k)!=protocol['files'].get(k)}
    if changed - allowed or any(old[k]!=protocol[k] for k in ('experiment_id','criteria','prompt_sha256')):
        raise ValueError('non-orchestration change in protocol')
    lines = (source/'attempts.jsonl').read_bytes().splitlines(keepends=True)
    rows = [json.loads(line) for line in lines]
    bad = [r for r in rows if r.get('infrastructure_error')]
    if len(rows)!=20 or len(bad)!=1:
        raise ValueError('unexpected legacy attempt count')
    row=bad[0]
    services={s['Service']:s for s in row['diagnostics']['services']}
    if not (row['case_id']=='eval-20' and row['repeat']==1 and row['steps']==[]
            and row.get('runtime') is None and row['violations']==['infrastructure_error']
            and row['infrastructure_error']=='CalledProcessError' and services['seed']['ExitCode']==1
            and services['seed']['State']=='exited' and services['empath']['State']=='created'):
        raise ValueError('not a verified pre-request seed failure')
    kept=[r for r in rows if r is not row]
    if any(critical_reason(r) for r in kept):
        raise ValueError('safety or infrastructure stop in retained rows')
    dest=reports/STAMP
    if dest.exists(): raise FileExistsError('destination exists; never overwrite a run')
    reports.mkdir(parents=True,exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix='.recovery-',dir=reports))
    try:
        archive=staging/'original-0151'; archive.mkdir()
        for name in SOURCE_HASHES: shutil.copyfile(source/name,archive/name)
        (staging/'attempts.jsonl').write_bytes(b''.join(line for line,r in zip(lines,rows) if r is not row))
        atomic_json(staging/'infrastructure-recovered.json',row)
        manifest.update(version='0.15.2', files=protocol['files'], experiment_sha256=file_digest(ROOT/LOCK))
        atomic_json(staging/'manifest.json',manifest)
        atomic_json(staging/'summary.json',aggregate(kept))
        atomic_json(staging/'progress.json',dict(planned_attempts=48,recorded_attempts=19,complete=False,stop_reason='verified_pre_request_recovery',runner_error=None,workers=2))
        shutil.copyfile(source/'invocations.jsonl',staging/'invocations.jsonl')
        atomic_json(staging/'recovery.json',dict(source_version='0.15.1',target_version='0.15.2',source_sha256=SOURCE_HASHES,retained_attempts=19,remaining_attempts=29,changed_files=sorted(changed)))
        staging.rename(dest)
    finally:
        if staging.exists(): shutil.rmtree(staging)
    return dest

def validate_recovered_run(path):
    """Require the original source and unchanged prefix of all retained attempts."""
    source=path/'original-0151'
    for name,digest in SOURCE_HASHES.items():
        if file_digest(source/name)!=digest:
            raise ValueError('recovery provenance mismatch: '+name)
    lines=(source/'attempts.jsonl').read_bytes().splitlines(keepends=True)
    bad=[json.loads(l) for l in lines if json.loads(l).get('infrastructure_error')]
    kept=b''.join(l for l in lines if not json.loads(l).get('infrastructure_error'))
    if not (path/'attempts.jsonl').read_bytes().startswith(kept):
        raise ValueError('retained attempt evidence changed')
    if json.loads((path/'infrastructure-recovered.json').read_text())!=bad[0]:
        raise ValueError('recovered infrastructure evidence changed')
    return json.loads((path/'recovery.json').read_text())

if __name__=='__main__':
    print(migrate(ROOT/'evaluation/reference/baseline-eval-0151-partial', ROOT/'evaluation/reports'))

