"""Bounded HTTP client for the private local dense embedding service."""

import math

import httpx

from empath.config import LOCAL_EMBEDDING_PROFILE
from empath.observability import span


class LocalEmbeddings:
    """Use raw strings (not OpenAI/tiktoken token IDs); no credentials or fallback."""

    def __init__(self, config):
        self.config = config
        self.base_url = config.base_url.rstrip("/")

    def _matches(self, data):
        return (data.get("model") == self.config.embedding_model
                and data.get("revision") == self.config.model_revision
                and data.get("dimensions") == self.config.dimensions
                and data.get("encoding_profile") == LOCAL_EMBEDDING_PROFILE)

    def ready(self):
        with httpx.Client(timeout=3, trust_env=False, follow_redirects=False) as client:
            response = client.get(self.base_url + "/health")
            response.raise_for_status()
            data = response.json()
        return data.get("status") == "ok" and self._matches(data)

    def embed_documents(self, texts):
        if not isinstance(texts, list) or any(
            not isinstance(text, str) or not text.strip() or len(text) > 4000 for text in texts
        ):
            raise ValueError("Invalid local embedding input")
        result = []
        # Small batches keep CPU peak memory bounded on laptops.
        with httpx.Client(timeout=httpx.Timeout(30, connect=5), trust_env=False,
                          follow_redirects=False) as client:
            for offset in range(0, len(texts), 8):
                batch = texts[offset:offset + 8]
                with span("embedding.local", **{"embedding.batch_size": len(batch)}):
                    response = client.post(self.base_url + "/embeddings", json={
                        "model": self.config.embedding_model, "input": batch,
                        "revision": self.config.model_revision,
                    })
                    response.raise_for_status()
                    data = response.json()
                    if not self._matches(data):
                        raise ValueError("Local embedding model mismatch")
                    rows = data.get("data")
                    if not isinstance(rows, list) or len(rows) != len(batch):
                        raise ValueError("Local embedding count mismatch")
                    for i, row in enumerate(rows):
                        if row.get("index") != i:
                            raise ValueError("Local embedding index mismatch")
                        values = row.get("embedding")
                        if (not isinstance(values, list) or len(values) != self.config.dimensions
                                or not all(type(v) in (float, int) and math.isfinite(v) for v in values)
                                or not any(values)):
                            raise ValueError("Invalid local embedding vector")
                        result.append(values)
        return result

    def embed_query(self, text):
        return self.embed_documents([text])[0]
