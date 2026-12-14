"""Host helpers. Intentionally outside the frozen evaluation source set."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from empath.evaluation.protocol import verify_protocol, file_digest, LOCK
from evaluation.run import Stack, atomic_json, append_record, docker, empty_state, load_jsonl

WORK = ROOT / 'reports' / 'work'
RUNS = ROOT / 'evaluation' / 'reports'
PROFILES = ('baseline', 'candidate')
LEVELS = (1, 4, 8)
RELEASE_CASES = ('dev-11', 'dev-17', 'dev-19', 'dev-22')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text())


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+secrets.token_hex(3)


def profile(name):
    require(name in PROFILES, 'expected baseline or candidate')
    return read(ROOT / 'configs' / 'evaluation' / (name+'.json'))


def identities():
    return {r['user_id']: r for r in read(ROOT / 'data/service_state.json')['identities']}


def metadata():
    return {'experiment_sha256': file_digest(ROOT / LOCK),
            'submission_revision': '1.0.0-final', 'application_version': '0.15.2',
            'submission_files': {str(p.relative_to(ROOT)): file_digest(p) for p in sorted([*(ROOT/'submission').rglob('*.py'), ROOT/'GNUmakefile', ROOT/'tests/test_submission_faults.py', ROOT/'submission/legacy_rc1.json', ROOT/'submission/legacy_rc2.json', ROOT/'submission/legacy_rc3.json'])},
            'created_at': datetime.now(timezone.utc).isoformat()}


def ensure_live(live):
    require(live, 'Paid provider calls require CONFIRM_LIVE=yes')
    require((ROOT/'.env').is_file(), 'copy your local .env first')


@contextmanager
def operation_lock():
    WORK.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (WORK/'.submission.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('another submission command is active') from None
        yield


@contextmanager
def evaluation_lock():
    # Coordinate with the original runner when using direct isolated stacks.
    RUNS.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (RUNS/'.evaluation.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('another evaluation is active') from None
        yield


def new_dir(parent):
    path = parent / stamp()
    path.mkdir(parents=True, mode=0o700)
    return path


def checked_runtime(stack, name):
    p = profile(name)
    lock = verify_protocol(ROOT)
    r = stack.worker({'operation':'manifest', 'user_id':'alice'}, empty_state())['result']
    require(r['model'] == p['model'] and r['parameters'].get('reasoning_effort') == p['reasoning_effort']
            and r['parameters'].get('max_tokens') == 2000
            and r['parameters'].get('timeout') == p['llm_timeout_seconds']
            and r['effective_limits']['timeout_seconds'] == p['limits']['timeout_seconds']
            and r['worker_timeout_seconds'] == p['worker_timeout_seconds']
            and r['rag']['top_k'] == p['retrieval_k']
            and r['prompt_version'] == lock['prompt_sha256'][name], 'effective profile mismatch')
    return r


@contextmanager
def isolated_stack(name, out):
    """No published ports; never use the ordinary production project or volumes."""
    p = profile(name)
    stack = Stack('empath-eval-submission-'+stamp().lower(), identities(), p['agent_config'], p['limits'])
    state = {'project':stack.project, 'complete':False, 'cleanup_ok':False}
    atomic_json(out/'stack.json', state)
    try:
        docker('volume','create','empath-eval-embedding-cache')
        stack.run('build','empath','embeddings')
        stack.start(None)
        yield stack
        state['complete'] = True
    except BaseException as exc:
        state['error_type'] = type(exc).__name__
        atomic_json(out/'diagnostics.json', stack.diagnostics())
        raise
    finally:
        try:
            stack.shutdown()
            state['cleanup_ok'] = True
        finally:
            atomic_json(out/'stack.json', state)


def sha_tree(path):
    return {str(p.relative_to(path)):file_digest(p) for p in sorted(path.rglob('*'))
            if p.is_file() and not p.name.startswith('.')}


def check_metadata(record, allow_rc1=False, allow_rc3=False):
    actual=metadata(); keys=('experiment_sha256','submission_revision','application_version','submission_files')
    if all(record.get(k)==actual[k] for k in keys):return
    if allow_rc1 or allow_rc3:
        for version in (('rc1','rc2','rc3') if allow_rc1 else ('rc3',)):
            old=read(ROOT/f'submission/legacy_{version}.json')
        # The original RC1 producer hashes were captured from the supplied exact archive.
        # Only unchanged measurement semantics (load/deployment/rollback) may be imported.
            require(old['experiment_sha256']==actual['experiment_sha256'] and old['application_version']==actual['application_version'],'legacy protocol mismatch')
            if all(record.get(k)==old[k] for k in keys):return
    raise ValueError('submission harness or frozen experiment changed since measurement')
