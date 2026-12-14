import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from empath import deployment
from empath.config import ConfigError, ModelConfig, load_config
from empath.llm.factory import create_model


def settings(**kwargs):
    return ModelConfig(**{
        'provider': 'moonshot', 'name': 'kimi-k3',
        'base_url': 'https://api.moonshot.ai/v1', 'api_key_env': 'KIMI_API_KEY',
        **kwargs,
    })


def test_factory(monkeypatch):
    monkeypatch.setenv('KIMI_API_KEY', 'dummy')
    module = ModuleType('langchain_moonshot')
    module.ChatMoonshot = MagicMock()
    monkeypatch.setitem(sys.modules, 'langchain_moonshot', module)
    assert create_model(settings()) is module.ChatMoonshot.return_value
    module.ChatMoonshot.assert_called_once_with(model='kimi-k3',
        base_url='https://api.moonshot.ai/v1', api_key='dummy', timeout=30,
        max_tokens=2000, max_retries=0, reasoning_effort='low')


@pytest.mark.parametrize('effort', ['low', 'high', 'max'])
def test_effort(effort):
    assert settings(parameters={'reasoning_effort': effort}).parameters['reasoning_effort'] == effort


@pytest.mark.parametrize('params', [{'reasoning_effort': 'disabled'}, {'reasoning_effort': []}, {'max_retries': 1}])
def test_invalid_parameters(params):
    with pytest.raises(ValidationError):
        settings(parameters=params)


def test_missing_endpoint():
    with pytest.raises(ValidationError):
        settings(base_url=None)


def test_missing_key(monkeypatch):
    monkeypatch.delenv('KIMI_API_KEY', raising=False)
    with pytest.raises(ConfigError, match='KIMI_API_KEY'):
        create_model(settings())


def test_profile(monkeypatch):
    for key, value in {'KIMI_MODEL':'kimi-k3', 'KIMI_BASE_URL':'https://api.moonshot.ai/v1',
                       'KIMI_REASONING_EFFORT':'low', 'EMBEDDING_MODEL':'text-embedding-3-small'}.items():
        monkeypatch.setenv(key, value)
    cfg = load_config(Path('configs/nimbusdesk-kimi.yml'))
    assert cfg.model.provider == 'moonshot'
    assert cfg.model.parameters['reasoning_effort'] == 'low'
    assert cfg.rag.api_key_env == cfg.memory.api_key_env == 'OPENAI_API_KEY'
    assert 'get_account' in cfg.agent.tools


@pytest.mark.parametrize('model_ids, expected', [(['kimi-k3'], True), (['other'], False)])
def test_metadata_list(monkeypatch, model_ids, expected):
    monkeypatch.setenv('KIMI_API_KEY', 'dummy')
    client = MagicMock()
    response = client.__enter__.return_value.get.return_value
    response.json.return_value = {'data': [{'id': x} for x in model_ids]}
    monkeypatch.setattr(deployment.httpx, 'Client', lambda **kw: client)
    assert deployment.model_ready(SimpleNamespace(model=settings())) is expected
    client.__enter__.return_value.get.assert_called_once_with(
        'https://api.moonshot.ai/v1/models', headers={'Authorization': 'Bearer dummy'})
