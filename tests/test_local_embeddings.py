"""No model weights or paid API calls are needed for these contract tests."""

import importlib.util
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError

from empath import deployment, rag
from empath.config import ROOT, RagConfig, load_config
from empath.embeddings import LocalEmbeddings

SPEC = importlib.util.spec_from_file_location("local_embedding_server", ROOT / "embedding_service/server.py")
server = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(server)


def settings(**kwargs):
    return RagConfig(**{
        "embedding_provider": "local", "embedding_model": server.MODEL,
        "model_revision": server.REVISION, "dimensions": server.DIMENSIONS,
        "api_key_env": None, "base_url": "http://embeddings:8080/v1", **kwargs,
    })


def test_local_profile_without_openai(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("EMBEDDING_MODEL", raising=False)
    for key, value in {"KIMI_MODEL": "kimi-k3", "KIMI_BASE_URL": "https://api.moonshot.ai/v1",
                       "KIMI_REASONING_EFFORT": "low"}.items():
        monkeypatch.setenv(key, value)
    cfg = load_config(Path("configs/nimbusdesk-kimi-local.yml"))
    assert cfg.model.provider == "moonshot"
    for setting in (cfg.rag, cfg.memory):
        assert setting.api_key_env is None
        assert setting.embedding_provider == "local"
        assert setting.embedding_model == server.MODEL
        assert setting.model_revision == server.REVISION
        assert setting.dimensions == server.DIMENSIONS
        assert isinstance(rag.embedding(setting), LocalEmbeddings)


@pytest.mark.parametrize("override", [{"api_key_env": "OPENAI_API_KEY"}, {"model_revision": "main"},
                                       {"base_url": None}, {"base_url": "http://u:p@embeddings/v1"},
                                       {"base_url": "http://embeddings:8080/health"}])
def test_invalid_local_configuration(override):
    with pytest.raises(ValidationError):
        settings(**override)


def test_fingerprint_keeps_old_indexes_and_separates_revision():
    old = RagConfig(embedding_model="text-embedding-3-small")
    assert rag.fingerprint(old) == json.dumps(["text-embedding-3-small", None, 1536])
    new = settings()
    assert rag.fingerprint(new) != rag.fingerprint(old)
    assert rag.fingerprint(new) != rag.fingerprint(settings(model_revision="a" * 40))
    assert rag.fingerprint(new) != rag.fingerprint(settings(dimensions=512))


class FakeEncoder:
    def __init__(self):
        self.calls = []

    def encode(self, texts, **kwargs):
        self.calls.append((texts, kwargs))
        return SimpleNamespace(tolist=lambda: [[1.0] + [0.0] * (server.DIMENSIONS - 1) for _ in texts])


def test_http_contract_batches_and_query(monkeypatch):
    model = FakeEncoder()
    monkeypatch.setattr(server, "load_encoder", lambda: model)
    with TestClient(server.app) as client:
        monkeypatch.setattr(httpx, "Client", lambda **kw: nullcontext(client))
        adapter = rag.embedding(settings())
        assert adapter.ready()
        assert len(adapter.embed_documents(["Документ"] * 10)) == 10
        assert len(adapter.embed_query("Запрос")) == 1024
        assert [len(texts) for texts, _ in model.calls] == [1, 8, 2, 1]
        assert model.calls[-1][1]["normalize_embeddings"] is True


@pytest.mark.parametrize("change", [
    {"revision": "other"}, {"dimensions": 2}, {"encoding_profile": "other"}, {"data": []},
    {"data": [{"index": 1, "embedding": [1.0] * 1024}]},
    {"data": [{"index": 0, "embedding": [1.0]}]},
    {"data": [{"index": 0, "embedding": [0.0] * 1024}]},
    {"data": [{"index": 0, "embedding": ["1"] * 1024}]},
])
def test_adapter_rejects_bad_response(monkeypatch, change):
    client = MagicMock()
    response = client.__enter__.return_value.post.return_value
    response.json.return_value = {**server.META, "data": [{"index": 0, "embedding": [1.0] * 1024}], **change}
    monkeypatch.setattr(httpx, "Client", lambda **kw: client)
    with pytest.raises(ValueError):
        LocalEmbeddings(settings()).embed_query("query")


def test_server_validation_does_not_echo_private_input(monkeypatch):
    monkeypatch.setattr(server, "load_encoder", FakeEncoder)
    with TestClient(server.app) as client:
        data = {"model": server.MODEL, "revision": server.REVISION, "input": ["secret" * 1000]}
        response = client.post("/v1/embeddings", json=data)
        assert response.status_code == 422 and "secret" not in response.text
        data.update(input=["private"], revision="other")
        assert client.post("/v1/embeddings", json=data).status_code == 400


def test_server_inference_errors_are_safe(monkeypatch):
    model = FakeEncoder()
    monkeypatch.setattr(server, "load_encoder", lambda: model)
    with TestClient(server.app) as client:
        def fail(*args, **kwargs):
            raise RuntimeError("private input")
        monkeypatch.setattr(model, "encode", fail)
        response = client.post("/v1/embeddings", json={"model": server.MODEL,
            "revision": server.REVISION, "input": ["text"]})
        assert response.status_code == 503 and "private" not in response.text


def test_readiness_checks_local_provider(monkeypatch):
    cfg = SimpleNamespace(rag=settings(), memory=settings())
    monkeypatch.setattr(deployment, "http_ok", lambda url: True)
    monkeypatch.setattr(deployment, "database_ready", lambda cfg: True)
    monkeypatch.setattr(LocalEmbeddings, "ready", lambda self: False)
    result = deployment.readiness(cfg)
    assert not result["rag_embeddings"] and not result["memory_embeddings"]


def test_overlay_network_and_dependencies():
    spec = yaml.safe_load((ROOT / "compose.embeddings.yml").read_text())
    svc = spec["services"]
    assert "ports" not in svc["embeddings"] and "env_file" not in svc["embeddings"]
    assert "embedding_cache" in spec["volumes"]
    assert all(svc[name]["depends_on"]["embeddings"]["condition"] == "service_healthy"
               for name in ("seed", "empath"))


def test_deployment_failure_reports_stage_not_secrets(monkeypatch, capsys):
    def fail():
        raise ValueError("private token")
    monkeypatch.setattr(deployment, "config", fail)
    assert deployment.main() == 1
    error = capsys.readouterr().err
    assert "config: ValueError" in error and "private token" not in error
