from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import yaml

from empath import deployment


def test_compose_dependencies_and_isolation():
    spec = yaml.safe_load(Path('compose.yml').read_text())
    services = spec['services']
    assert services['empath']['depends_on']['seed']['condition'] == 'service_completed_successfully'
    assert services['seed']['depends_on']['postgres']['condition'] == 'service_healthy'
    assert services['empath']['environment']['NIMBUS_URL'] == 'http://nimbusdesk:8001'
    assert services['nimbusdesk']['environment']['NIMBUS_DB'].startswith('/var/lib/nimbusdesk/')
    assert 'ports' not in services['nimbusdesk']
    assert 'env_file' not in services['tests']
    assert 'volumes' not in services['test-db']
    assert 'test-db' in services['tests']['environment']['EMPATH_TEST_DATABASE_URL']


def test_database_probe_rejects_wrong_fingerprint(monkeypatch):
    cfg = SimpleNamespace(rag=SimpleNamespace(embedding_model='test', base_url=None, dimensions=2))
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.execute.return_value.fetchone.side_effect = [(1,), ('wrong',)]
    monkeypatch.setattr(deployment, 'connect', lambda: conn)
    assert not deployment.database_ready(cfg)


def test_readiness_is_fail_closed(monkeypatch):
    monkeypatch.setattr(deployment, 'http_ok', lambda url: '8000' in url)
    monkeypatch.setattr(deployment, 'database_ready', lambda cfg: True)
    assert deployment.readiness(None) == {'empath': True, 'postgres_and_index': True, 'nimbusdesk': False}


def test_model_probe_no_generation(monkeypatch):
    monkeypatch.setenv('TEST_LLM_KEY', 'dummy')
    model = SimpleNamespace(api_key_env='TEST_LLM_KEY', base_url='http://example.invalid/v1', name='org/model')
    probe = MagicMock(return_value=True)
    monkeypatch.setattr(deployment, 'http_ok', probe)
    assert deployment.model_ready(SimpleNamespace(model=model))
    probe.assert_called_once_with('http://example.invalid/v1/models/org%2Fmodel', headers={'Authorization': 'Bearer dummy'})


def test_health_reports_llm_separately(monkeypatch, capsys):
    monkeypatch.setattr(deployment, 'config', lambda: None)
    monkeypatch.setattr(deployment, 'readiness', lambda cfg: {'empath': True})
    monkeypatch.setattr(deployment, 'http_ok', lambda url: True)
    monkeypatch.setattr(deployment, 'model_ready', lambda cfg: False)
    monkeypatch.setattr('sys.argv', ['deployment', 'health'])
    assert deployment.main() == 0
    assert '"llm_metadata": false' in capsys.readouterr().out
