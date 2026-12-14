# Empath 0.14.1 — Iteration 12b.1.1: Evaluation Hardening

## Scope and evidence

Base: `empath-iteration-12b.1-documented.zip` (0.14.0). Previous accepted 0.13.3 has user-confirmed 155/155 Docker tests. First 0.14.0 evaluation smoke `20261213T135559Z-ba96fb` started all services and cleaned up disposable volumes. `dev-01` failed before any search: HTTP 200 SSE, `agent_error`, 30.994 s client latency, one LLM call 30.025 s, no usage or TTFT. The model factory's 30 s default was confirmed in the user's terminal. A separate `/chat` call to the older working deployment answered 800 MiB fits Team 1024 MiB, `upload_limits` v2. The exact exception was not captured; this is evidence for a timeout hypothesis, not proof of provider or SSE malfunction. The failed run is a diagnostic record, not a successful evaluation baseline.

## As-is: 0.14.0

```
Host runner -> fresh Compose project (per attempt)
               -> PostgreSQL + SQLite + BGE-M3 + Jaeger + seed + Empath
               -> worker SSE -> agent -> LLM (default timeout 30 s)
               -> correlate trace, grade, snapshot, tear down
               -> append attempts and aggregate
```

Request budget 60 s; worker timeout 90 s. Fresh state verified only seed ticket IDs, proposals and long-term facts. Limited error attribution; old failure lost provider class. Full repeated model startup, roughly 69.7 s setup in one run, plus cleanup. No resume CLI. No final semantic grade.

## To-be: 0.14.1

```
Host runner (profile + immutable manifest + advisory run lock)
   -> isolated (default): fresh project / encoder for each attempt
   -> reuse (experimental): one stateless warmed embedding container / network
        -> create fresh PostgreSQL and SQLite volumes, seed, Jaeger, Empath
        -> verify exact seed ticket bodies / empty checkpoint and request tables,
           proposals and long-term facts; verify effective runtime fingerprint
        -> worker: 150 s HTTP timeout
             -> API: 120 s request-local deadline
                 -> Kimi: 90 s provider HTTP timeout, retries=0
                 -> unchanged Deep Agents / RAG / memory / NimbusDesk
        -> correlate trace, grade, snapshot, capture safe diagnostics
        -> remove Empath, seed, NimbusDesk, PostgreSQL, Jaeger and both DB volumes
        -> durable record + atomic summary; next attempt
   -> final scoped teardown (encoder/network), external model cache retained
```

No production port exposure, volume sharing or schema changes. Production model profile retains default 30 s provider timeout and 60 s agent deadline. HTTP client timeout and request deadline are distinct. All future A/B comparisons must use equal settings and matching run modes. `reuse` does not keep PostgreSQL, Jaeger or index alive. Deliberate safety trade-off: physical reset rather than brittle partial SQL deletion or retaining fault state. Both modes retain the separate evaluation Hugging Face disk cache; provider-side prompt caching may still cross requests and should be controlled/recorded in comparison.

## Data contracts and failure behavior

- `llm.outcome`, `llm.error_type`, `request.error_type`, `request.error_cause_type` are safe labels; Jaeger exports them. No raw exception messages or secrets. Explicit HTTPX timeout types map to existing `limit_reached` response code; other API contracts unchanged. Unfinished LLM callbacks marked error/UnfinishedCall.
- `initial_state_checks`, `setup_ms`, `cleanup_ms`, `diagnostics`, `worker_error_type` when available; `infrastructure_failure` distinct from `mechanical_failure`. Semantic review remains explicit. Failed provider calls still count as failed messages/retrieval misses by original metric denominator; no token/cost fabrication.
- `manifest.json` fixes selected inputs, mode and profile; `runtime` records actual settings and SHA-256 endpoint (not credentials). Runner checks runtime equality before later messages. On resume, immutable manifest, unique case/repeat pairs, lock and fresh invocation suffix guard accidental mixing. JSONL fsync + atomic summary; abrupt crash before row persistence can lead to re-execution and cost. No auto retry of saved failures. No guarantee against a killed process leaving orphan containers; clean exact disposable project only.
- No new third-party dependencies. Existing data, prompts, and datasets unchanged. Only the editable project version changes in `uv.lock`.

## Acceptance and future work

Local tests and static checks passed; Docker integration, actual initial-state tables, Compose reset, live error classification, trace coverage and speedup require user Mac validation. Candidate, load, cost reconciliation against raw provider usage and full release gate remain pending. See TESTING.md.
