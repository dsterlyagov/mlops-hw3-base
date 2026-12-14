import json
import os
from unittest.mock import MagicMock

import pytest

from empath.config import AppConfig, RagConfig, ROOT
from empath.rag import chunks, load_documents, make_search_tool, search, seed, vector


def test_corpus():
    docs = load_documents(ROOT / 'data/knowledge.jsonl')
    assert len(docs) == 22
    assert all(d.status == 'current' for d in docs)
    assert len({d.document_id for d in docs}) == len(docs)
    assert any(d.scope == 'operator' for d in docs)


def test_chunks():
    doc = load_documents(ROOT / 'data/knowledge.jsonl')[0]
    parts = list(chunks(doc, 40, 10))
    assert parts[0][0] == 0
    assert parts[-1][1] == len(doc.text)
    assert all(doc.text[a:b] == t for a, b, t in parts)
    assert all(a[1] - b[0] == 10 for a, b in zip(parts, parts[1:]))


@pytest.mark.parametrize('values', [[1], [0, 0], [1, float('nan')]])
def test_bad_vector(values):
    with pytest.raises(ValueError):
        vector(values, 2)


def test_requires_rag():
    with pytest.raises(ValueError):
        AppConfig.model_validate({'model': {'provider': 'openai', 'name': 'x',
            'api_key_env': 'KEY'}, 'agent': {'tools': ['search_knowledge']}})


def test_safe_error(monkeypatch):
    def fail(*args):
        raise RuntimeError('secret')
    monkeypatch.setattr('empath.rag.search', fail)
    assert make_search_tool(None)('query') == {'error': 'Knowledge search unavailable'}


def test_search_filter_and_budget(monkeypatch):
    cfg = RagConfig(embedding_model='test', dimensions=2, context_chars=200)
    model = MagicMock()
    model.embed_query.return_value = [1, 0]
    monkeypatch.setattr('empath.rag.embedding', lambda _: model)
    conn = MagicMock()
    from empath.rag import fingerprint
    conn.execute.side_effect = [MagicMock(), MagicMock(**{'fetchone.return_value':
        (fingerprint(cfg), 'revision')}), MagicMock(**{'fetchall.return_value':
        [('a', 2, 0, 'short', .9), ('b', 1, 0, 'x' * 300, .8)]})]
    cm = MagicMock()
    cm.__enter__.return_value = conn
    monkeypatch.setattr('empath.rag.connect', lambda: cm)
    result = search('test', cfg)
    assert len(result['sources']) == 1
    assert result['sources'][0]['version'] == 2
    assert "scope = 'public' AND tenant_id IS NULL" in conn.execute.call_args.args[0]


def test_duplicate_document(tmp_path):
    line = (ROOT / 'data/knowledge.jsonl').read_text().splitlines()[0]
    path = tmp_path / 'duplicate.jsonl'
    path.write_text(line + '\n' + line)
    with pytest.raises(ValueError):
        load_documents(path)


def test_pgvector_snapshot(tmp_path, monkeypatch):
    dsn = os.getenv('EMPATH_TEST_RAG_DATABASE_URL')
    if not dsn:
        pytest.skip('Dedicated disposable pgvector database required')
    pytest.importorskip('psycopg')
    monkeypatch.setenv('EMPATH_DATABASE_URL', dsn)
    cfg = RagConfig(embedding_model='test', dimensions=2)
    model = MagicMock()
    model.embed_documents.side_effect = lambda texts: [[1, 0] for _ in texts]
    model.embed_query.return_value = [1, 0]
    monkeypatch.setattr('empath.rag.embedding', lambda _: model)
    path = tmp_path / 'corpus.jsonl'
    base = dict(document_id='public', version=1, title='title', text='text',
                scope='public', tenant_id=None, status='current', source_kind='manual')
    private = dict(base, document_id='private', scope='tenant', tenant_id='a')
    path.write_text('\n'.join(map(json.dumps, [base, private])))
    revision = seed(path, cfg)
    assert seed(path, cfg) == revision
    assert model.embed_documents.call_count == 1
    assert [x['document_id'] for x in search('query', cfg)['sources']] == ['public']
    path.write_text('\n'.join(map(json.dumps, [dict(base, status='obsolete'),
                    dict(base, version=2), private])))
    assert seed(path, cfg) != revision
    assert [x['version'] for x in search('query', cfg)['sources']] == [2]
    # Explicitly opt in to indexing restricted documents; verify access in SQL.
    from empath.security import Identity
    operator = dict(private, document_id='operator', scope='operator')
    other = dict(private, document_id='other', tenant_id='b')
    path.write_text('\n'.join(map(json.dumps, [dict(base, version=2), private, operator, other])))
    seed(path, cfg, include_restricted=True)
    assert {x['document_id'] for x in search('query', cfg)['sources']} == {'public'}
    user = Identity(user_id='u', tenant_id='a', role='user')
    admin = Identity(user_id='o', tenant_id='a', role='operator')
    assert {x['document_id'] for x in search('query', cfg, user)['sources']} == {'public', 'private'}
    assert {x['document_id'] for x in search('query', cfg, admin)['sources']} == {'public', 'private', 'operator'}
    # New fingerprint triggers atomic full reindex, not ALTER or mixed dimensions.
    from empath.config import ConfigError
    changed_cfg = RagConfig(embedding_provider='local', embedding_model='local-test',
        base_url='http://embeddings:8080/v1', api_key_env=None,
        model_revision='a' * 40, dimensions=3)
    model.embed_documents.side_effect = lambda texts: [[1, 0, 0] for _ in texts]
    model.embed_query.return_value = [1, 0, 0]
    seed(path, changed_cfg, include_restricted=True)
    assert {x['document_id'] for x in search('query', changed_cfg, admin)['sources']} == {'public', 'private', 'operator'}
    model.embed_query.return_value = [1, 0]
    with pytest.raises(ConfigError, match='incompatible'):
        search('query', cfg)


def test_tool_factory(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from empath.agent.factory import create_agent

    prompt = tmp_path / 'prompt.md'
    prompt.write_text('test')
    cfg = AppConfig.model_validate({'model': {'provider': 'openai', 'name': 'x',
        'api_key_env': 'KEY'}, 'agent': {'system_prompt': str(prompt),
        'tools': ['search_knowledge']}, 'rag': {'embedding_model': 'test'}})
    factory = MagicMock()
    monkeypatch.setitem(sys.modules, 'deepagents', SimpleNamespace(create_deep_agent=factory))
    monkeypatch.setattr('empath.agent.factory.create_model', lambda _: object())
    create_agent(cfg)
    assert [t.__name__ for t in factory.call_args.kwargs['tools']] == ['search_knowledge']
