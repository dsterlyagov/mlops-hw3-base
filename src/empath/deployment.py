"""Container initialization and bounded, non-generating readiness probes."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

import httpx

from empath.config import ROOT, load_config
from empath.rag import connect, fingerprint, seed


def config():
    return load_config(Path(os.getenv("EMPATH_CONFIG", "configs/nimbusdesk.yml")))


def http_ok(url, **kwargs):
    with httpx.Client(timeout=3, follow_redirects=False, trust_env=False) as client:
        return client.get(url, **kwargs).is_success


def check(fn):
    try:
        return bool(fn())
    except Exception:
        return False


def database_ready(cfg):
    with connect() as conn:
        if conn.execute("SELECT 1").fetchone() != (1,):
            return False
        if cfg.rag:
            row = conn.execute("SELECT fingerprint FROM knowledge_index").fetchone()
            return bool(row and row[0] == fingerprint(cfg.rag))
        return True


def model_ready(cfg):
    model = cfg.model
    key = os.environ.get(model.api_key_env)
    if not key:
        return False
    base = (model.base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    if getattr(model, "provider", None) == "moonshot":
        # The list endpoint was verified on the user's actual account.
        with httpx.Client(timeout=3, follow_redirects=False, trust_env=False) as client:
            response = client.get(base + "/models", headers={"Authorization": "Bearer " + key})
            response.raise_for_status()
            return any(item.get("id") == model.name for item in response.json()["data"])
    return http_ok(base + "/models/" + quote(model.name, safe=""),
                   headers={"Authorization": "Bearer " + key})


def readiness(cfg):
    results = {
        "empath": check(lambda: http_ok("http://127.0.0.1:8000/health")),
        "postgres_and_index": check(lambda: database_ready(cfg)),
        "nimbusdesk": check(lambda: http_ok(os.getenv("NIMBUS_URL", "http://nimbusdesk:8001") + "/health")),
    }
    for name in ("rag", "memory"):
        settings = getattr(cfg, name, None)
        if getattr(settings, "embedding_provider", None) == "local":
            from empath.embeddings import LocalEmbeddings

            results[name + "_embeddings"] = check(lambda: LocalEmbeddings(settings).ready())
    return results


def main():
    stage = "config"
    try:
        cfg = config()
        mode = sys.argv[1]
        stage = mode
        if mode == "seed":
            if cfg.rag is None:
                raise ValueError("RAG required for NimbusDesk")
            revision = seed(ROOT / "data/knowledge.jsonl", cfg.rag,
                            include_restricted=os.getenv("EMPATH_INCLUDE_RESTRICTED") == "1")
            print(json.dumps({"index_revision": revision}))
            return 0
        if mode not in ("ready", "health"):
            return 2
        results = readiness(cfg)
        if mode == "health":
            results["jaeger"] = check(lambda: http_ok("http://jaeger:16686/"))
        ok = all(results.values())
        if mode == "health":
            # Metadata access only; no paid generation and no guarantee of inference.
            results["llm_metadata"] = check(lambda: model_ready(cfg))
        print(json.dumps(results))
        return 0 if ok else 1
    except Exception as exc:
        # Never log exception bodies (provider responses may contain credentials or text).
        print(f"Deployment check failed at {stage}: {type(exc).__name__}; "
              "verify configuration and dependencies.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
