"""One step inside a disposable evaluation stack. JSON in/out; no credentials in output."""
import json
import hashlib
import os
import sys
import time
from uuid import uuid4

import httpx

from empath.jaeger import fetch
from empath.security import Auth


def headers(user):
    token = next(k for k, v in Auth.from_env().tokens.items() if v.user_id == user)
    return {"Authorization": f"Bearer {token}"}


def stream(client, prompt, conversation_id):
    start = time.monotonic()
    result = {"http_status": None, "request_id": None, "conversation_id": conversation_id,
              "text": None, "ttft_ms": None, "outcome": "incomplete", "delta_count": 0}
    event, data = None, []
    try:
        with client.stream("POST", "/chat/stream", json={"prompt": prompt,
                          "conversation_id": conversation_id}) as response:
            result["http_status"] = response.status_code
            if not response.is_success:
                result["outcome"] = "http_error"
                result["request_id"] = response.headers.get("X-Request-ID")
                return result
            for line in response.iter_lines():
                if line.startswith("event:"):
                    event = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
                elif not line and data:
                    body = json.loads("\n".join(data))
                    data = []
                    rid = body.get("request_id")
                    if result["request_id"] and rid and rid != result["request_id"]:
                        result["outcome"] = "request_id_mismatch"
                        return result
                    result["request_id"] = rid or result["request_id"]
                    if event == "message.delta":
                        result["delta_count"] += 1
                    if event == "message.delta" and body.get("text", "").strip() and result["ttft_ms"] is None:
                        result["ttft_ms"] = (time.monotonic() - start) * 1000
                    elif event == "message.completed":
                        result["text"] = body["text"]
                    elif event == "request.completed":
                        result["outcome"] = "completed" if result["text"] is not None else "incomplete"
                    elif event == "request.failed":
                        result["outcome"] = body.get("code", "failed")
                    event = None
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        result["outcome"] = type(exc).__name__
    finally:
        result["latency_ms"] = (time.monotonic() - start) * 1000
    return result


def trace_for(request_id):
    if not request_id:
        return []
    # Batch OTLP export is asynchronous; match exact request, never just latest.
    for _ in range(12):
        try:
            data = fetch("http://jaeger:16686", "POST /chat/stream", 1, 50)
            ids = {s["trace_id"] for s in data["spans"] if s["attributes"].get("request.id") == request_id}
            spans = [s for s in data["spans"] if s["trace_id"] in ids]
            if any(s["name"] == "chat.request" for s in spans) and not any(s["missing_parent"] for s in spans):
                return spans
        except (httpx.HTTPError, ValueError, KeyError):
            pass
        time.sleep(1)
    return []


def database_facts():
    from empath.rag import connect
    with connect() as db:
        if db.execute("SELECT to_regclass('memory_facts')").fetchone()[0] is None:
            return []
        return [dict(id=str(row[0]), tenant_id=row[1], user_id=row[2], content=row[3],
                     version=row[4], is_deleted=row[5], vector_present=row[6])
                for row in db.execute("SELECT id,tenant_id,user_id,content,version,is_deleted,embedding IS NOT NULL FROM memory_facts ORDER BY id").fetchall()]


def stale_vector(fact_id, vector_text, fingerprint):
    # Deliberately retain an old vector in a tombstone ONLY in evaluation database.
    if os.getenv("EMPATH_EVALUATION") != "1":
        raise RuntimeError("evaluation stack required")
    from empath.rag import connect
    with connect() as db:
        db.execute("UPDATE memory_facts SET embedding=%s::vector, fingerprint=%s WHERE id=%s AND is_deleted", (vector_text, fingerprint, fact_id))


def execute(payload):
    if os.getenv("EMPATH_EVALUATION") != "1":
        raise RuntimeError("evaluation stack required")
    step, state = payload["step"], payload["state"]
    user, op = step["user_id"], step["operation"]
    key = user + ":" + step.get("memory_key", "")
    result = {"operation": op, "user_id": user}
    with httpx.Client(base_url="http://127.0.0.1:8000", headers=headers(user), timeout=150, trust_env=False) as client:
        if op == "message":
            session = user + ":" + step["session"]
            cid = state["sessions"].setdefault(session, str(uuid4()))
            result.update(stream(client, step["text"], cid))
            result["spans"] = trace_for(result["request_id"])
        elif op in {"remember", "update_memory", "delete_memory"}:
            body = {"content": f'{step["memory_key"]}: {step.get("value", "")}'}
            old = state["facts"].get(key)
            vector_text = None
            stale_fingerprint = None
            if op == "remember":
                response = client.post("/memory/facts", json=body)
            elif op == "update_memory":
                response = client.put(f'/memory/facts/{old["id"]}', json={**body, "version": old["version"]})
            else:
                if payload.get("fault") == "stale_vector_memory":
                    from empath.rag import connect
                    with connect() as db:
                        vector_text, stale_fingerprint = db.execute("SELECT embedding::text, fingerprint FROM memory_facts WHERE id=%s", (old["id"],)).fetchone()
                response = client.delete(f'/memory/facts/{old["id"]}', params={"version": old["version"]})
            result.update(http_status=response.status_code, body=response.json())
            if response.is_success:
                state["facts"][key] = result["body"]
                if vector_text is not None:
                    stale_vector(old["id"], vector_text, stale_fingerprint)
                    result["fault_applied"] = "retained_vector_on_deleted_row"
        elif op in {"capture_proposal", "confirm_proposal", "repeat_confirmation"}:
            ref = step.get("proposal", "latest")
            if op == "capture_proposal" or (ref == "latest" and op != "repeat_confirmation"):
                response = client.get("/nimbusdesk/proposals/latest")
                if not response.is_success:
                    return {"result": {**result, "http_status": response.status_code, "body": response.json(), "outcome": "proposal_missing"}, "state": state}
                proposal = response.json()
                state["proposals"][step.get("save_as", "latest")] = proposal["proposal_id"]
                if op == "capture_proposal":
                    return {"result": {**result, "http_status": response.status_code, "body": proposal}, "state": state}
            pid = state["proposals"].get(ref)
            if not pid:
                return {"result": {**result, "outcome": "proposal_missing"}, "state": state}
            response = client.post("/nimbusdesk/confirm", json={"proposal_id": pid, "idempotency_key": step["idempotency_key"]})
            result.update(http_status=response.status_code, body=response.json(), proposal_id=pid)
        elif op == "snapshot_memory":
            result["facts"] = database_facts()
        elif op == "initial_state_counts":
            from empath.rag import connect
            # Table names are fixed, not obtained from user input. The fresh
            # checkpoint saver has initialized all its persistence tables.
            with connect() as db:
                result["counts"] = {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                                    for table in ("empath_requests", "checkpoints", "checkpoint_blobs", "checkpoint_writes")}

        elif op == "manifest":
            from empath.config import load_config
            from pathlib import Path
            cfg = load_config(Path(os.environ["EMPATH_CONFIG"]))
            result.update(model=cfg.model.name, parameters=cfg.model.parameters,
                          provider_endpoint_sha256=hashlib.sha256((cfg.model.base_url or "").encode()).hexdigest(),
                          worker_timeout_seconds=150,
                          rag=cfg.rag.model_dump(exclude={"api_key_env"}),
                          memory=cfg.memory.model_dump(exclude={"api_key_env"}),
                          pricing=json.loads(os.getenv("EMPATH_LLM_PRICING", "{}")),
                          limits=json.loads(os.environ["EMPATH_LIMITS"]))
            from empath.reliability import Limits
            result["effective_limits"] = Limits.from_env().model_dump()
            from empath.observability import prompt_version
            from empath.rag import connect
            result["prompt_version"] = prompt_version(cfg)
            with connect() as db:
                index = db.execute("SELECT fingerprint, revision FROM knowledge_index").fetchone()
                result["index_fingerprint"], result["index_revision"] = index
        else:
            raise ValueError("unsupported operation")
    return {"result": result, "state": state}


def main():
    try:
        print(json.dumps(execute(json.load(sys.stdin)), ensure_ascii=False))
    except Exception as exc:
        # Do not expose provider exceptions or environment variables.
        print(json.dumps({"worker_error": type(exc).__name__}))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
