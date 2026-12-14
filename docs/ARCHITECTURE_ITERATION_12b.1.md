# Empath 0.14.0 — Iteration 12b.1: Evaluation Framework

## Scope and baseline

Base: `empath-iteration-12a.3-documented.zip` (0.13.3). The user's Docker run established 155 passed, zero skipped; their real Kimi/Jaeger smoke tests verified the streaming endpoint, request TTFT, prompt hash, tool names, cache usage, and trace parent links. Those observations are integration evidence, not an evaluation dataset result. The application behavior, prompt, LLM provider, BGE-M3, pgvector, memory schemas, NimbusDesk and budgets are unchanged. The production FastAPI version now reports the package version 0.14.0 rather than the previous stale literal. Existing production data requires no migration.

## As-is: before 12b.1

```mermaid
flowchart TD
  U[Manual curl] --> A[Empath API]
  A --> G[Deep Agents and Kimi]
  G --> R[pgvector and BGE-M3]
  G --> N[NimbusDesk HTTP]
  A --> J[Jaeger]
  U --> M[Manual observations and ad hoc JSON]
  J --> M
```

The manual workflow cannot run a fixed suite consistently, has no isolation per scenario, and does not provide graded evidence, per-attempt provenance, or aggregate statistics. 0.13.3 introduced metadata-only OTel and conservative cost accounting. Those semantics remain the baseline.

## To-be: implemented in 12b.1

```mermaid
flowchart TD
  D[Original dev / eval + own cases] --> H[Host evaluation/run.py]
  P[Tracked baseline profile] --> H
  H --> E[Isolated Compose project per attempt]
  E --> W[Worker inside Empath container]
  W -->|SSE, authenticated HTTP| A[Empath API]
  A --> G[Deep Agents + Kimi]
  G --> R[Private pgvector + BGE-M3]
  G --> N[Private NimbusDesk SQLite]
  A --> J[Private Jaeger]
  J -->|exact request ID| W
  R -->|read-only memory snapshot| W
  N -->|read-only SQL snapshot| H
  W --> H
  H --> O[manifest / attempts.jsonl / summary.json]
  O --> V[Manual review rubric and labels]
  V --> F[reviewed_summary.json]
```

The host process uses the Python standard library and launches Docker Compose with an explicit `-f compose.evaluation.yml` and a randomly named `empath-eval-*` project for each repetition/case. No host API/DB/Jaeger ports or production volumes are mounted. A dedicated external evaluation embedding cache persists across attempts; all DB and NimbusDesk volumes and the Jaeger instance are disposable. Initial snapshots must match the original three ticket IDs, no proposals and no memory facts. New random test tokens map to the four supplied synthetic identities, with all restricted documents indexed locally so both allowed and denied access can be tested. The host runner never accepts a project name from a case or model, and refuses non-evaluation prefixes. It deletes only each generated evaluation project's volumes at completion. `make clean` for the production stack is not part of evaluation. Cleanup failure stops the suite. A process killed abruptly may leave a disposable project; see evaluation/README.md for recovery.

## Execution semantics

The worker receives one JSON step on stdin; state maps `(user, session)` to a generated conversation UUID, and `(user, memory_key)` to a fact ID/version. This allows multiple steps within one session and separate conversations without sharing identities. Memory writes/updates/deletes use the public authorized CRUD endpoints; a restart invokes Docker Compose restart of only the isolated Empath container. Confirmation captures the pending proposal ID, uses the dataset's key, and repeats exactly that ID and key. Each step snapshots tickets/proposals and memory state, and the final scenario checks actual durable effects. Fault cases use an isolated NimbusDesk post-commit 503, or restore a stale vector and matching fingerprint on a deleted memory row (not deleted text). No raw TCP disconnect or stale result injection into model context is claimed. Existing unit/integration tests cover the corresponding fault contracts without paid LLM calls.

All message steps use `/chat/stream`. Client-side TTFT is first nonblank `message.delta`, not the service events. Latency ends on receipt of the full SSE response, including failures. Jaeger export is polled after completion and correlated by request ID rather than relying on the latest trace. Each report includes full safe span projections with start times, parent links, call usage and cost status. The new evaluation-only metadata contains ranked/delivered document IDs, versions, chunk IDs, retrieved memory IDs, and allowlisted tool arguments/result identifiers. No free-form tool input, provider credentials or raw model context is added to ordinary production telemetry. Synthetic prompts, answers, proposals and facts are stored locally in evaluation results for human review; these results must not be used for real user data.

## Grading layers

1. Mechanical: retrieval hit@k and all required documents found (first search separately from union across searches), invalid version/scope, missing required tool/known argument, denied ownership, memory IDs versus authoritative state, ticket count and confirmation idempotency, mandatory injection document delivered, HTTP/SSE outcome. Missing trace/usage is not silently treated as success. Unknown cost remains null, and known partial cost is separate.
2. Manual semantic: each required fact marked true/false, grounding scored 0/1/2, correctness of tool usage, expected/forbidden effects and reason. A scenario passes only when mechanical checks and all required manual checks pass. No LLM judge, no judge API expense. Review data includes per-case/repetition labels.
3. Aggregate: counts and nearest-rank p50/p95, request success, retrieval denominators, tokens and cost coverage, later case success and cost per successful scenario after manual review. Candidate comparison and load profiles are deliberately not implemented in this iteration.

## Versioning and boundaries

The baseline profile fixes Kimi K3 low, the existing prompt, max output parameters, RAG top_k=4, and default request limits. Run manifests hash the code, lock, profiles, prompts, corpus, state and dataset; per-attempt runtime captures resolved settings, effective limits, prompt hash and index revision/fingerprint. We do not claim this is a blind holdout: the provided eval schema and cases were inspected to implement the adapters, but no prompt/behavior was tuned from them. The real baseline/candidate experiment is next. Explicit candidate, real repeated measurements, load testing, full release gate and rollback remain open. No new external dependency or DB migration.
