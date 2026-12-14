"""Frozen prompt-only experiment. Host-side; no SDK or Docker dependency."""
import hashlib
import json
from pathlib import Path

LOCK = 'configs/evaluation/experiment.json'
BASE_CFG = 'configs/nimbusdesk-kimi-eval.yml'
CAND_CFG = 'configs/nimbusdesk-kimi-eval-candidate.yml'
BASE_PROMPT = 'prompts/nimbusdesk.md'
CAND_PROMPT = 'prompts/nimbusdesk-candidate.md'


def file_digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen_paths(root):
    files = [root / n for n in ('pyproject.toml', 'uv.lock', 'Dockerfile', 'Makefile',
             'compose.evaluation.yml', 'compose.evaluation.parallel.yml', 'compose.yml', 'compose.embeddings.yml')]
    for pattern in ('src/**/*.py', 'configs/**/*.yml', 'configs/evaluation/*.json',
                    'prompts/*.md', 'skills/**/*.md', 'data/*.json*',
                    'evaluation/*.py', 'evaluation/datasets/*.json*',
                    'embedding_service/*.py', 'embedding_service/Dockerfile',
                    'embedding_service/requirements.txt'):
        files.extend(root.glob(pattern))
    return sorted({p.relative_to(root).as_posix() for p in files
                   if p.is_file() and p.relative_to(root).as_posix() != LOCK})


def verify_protocol(root: Path):
    lock = json.loads((root / LOCK).read_text())
    actual = {name: file_digest(root / name) for name in frozen_paths(root)}
    if actual != lock['files']:
        names = sorted(k for k in actual.keys() | lock['files'].keys()
                       if actual.get(k) != lock['files'].get(k))
        raise ValueError('changed experiment files: ' + ', '.join(names))
    base, cand = [json.loads((root / f'configs/evaluation/{name}.json').read_text())
                  for name in ('baseline', 'candidate')]
    if base['agent_config'] != BASE_CFG or cand['agent_config'] != CAND_CFG:
        raise ValueError('unexpected profile config')
    if cand != {**base, 'profile': 'candidate', 'agent_config': CAND_CFG}:
        raise ValueError('profile differs beyond prompt selection')
    baseline = (root / BASE_CFG).read_bytes()
    if baseline.count(BASE_PROMPT.encode()) != 1 or (root / CAND_CFG).read_bytes() != baseline.replace(BASE_PROMPT.encode(), CAND_PROMPT.encode()):
        raise ValueError('agent config differs beyond prompt path')
    prompts = {'baseline': file_digest(root / BASE_PROMPT), 'candidate': file_digest(root / CAND_PROMPT)}
    if lock['prompt_sha256'] != prompts or prompts['baseline'] == prompts['candidate']:
        raise ValueError('invalid prompt fingerprints')
    return lock
