# Empath 2.0 — Architecture as implemented, Iteration 11 (0.12.0)

## Inherited platform architecture (Iteration 10)

## Scope and component boundaries
One Python 3.13 service, FastAPI/CLI, native Deep Agents/LangGraph, PostgreSQL/pgvector. No new agent runtime. See ARCHITECTURE_ITERATION_09c.md for detailed inherited memory, RAG, security and lifecycle contracts. Those contracts remain in force. The new optional OpenTelemetry SDK exports traces via OTLP HTTP to a local Jaeger v2 all-in-one instance; console metric exporter emits aggregates. No external tracing service is required. CLI is not automatically instrumented at the HTTP boundary.

```mermaid
flowchart TD
  C[HTTP client] --> O[ASGI RequestTelemetry]
  O --> A[Auth / trusted identity]
  A --> J[Request journal / idempotency]
  J --> B[Budget / concurrency]
  B --> P[Agent preparation / memory retrieval]
  P --> G[Deep Agents / LangGraph]
  G --> L[LLM / tools / subagents]
  G --> R[RAG retrieval]
  J --> DB[(PostgreSQL + pgvector)]
  G --> DB
  R --> DB
  O --> T[OTel SDK]
  T --> V[Jaeger OTLP traces]
  T --> M[Console metric aggregates]
```

## Instrumentation and timing
`observability.py` owns the optional SDK setup, span context manager, sync instrumentation decorator, call tracker, ASGI middleware and metric instruments. `api.py` starts and shuts down providers in lifespan, wraps agent preparation and journal claim, attaches server request ID after claim. `journal.py` wraps terminal persistence. `rag.py` and `longterm.py` wrap retrieval and embedding calls. `reliability.py` uses existing budget callbacks to capture model/tool lifecycle and attempt spans. Call spans use callback run IDs, parent run if available, otherwise request root; not every framework-internal chain is tracked. Retrieval spans may be siblings rather than children of tool spans. No message text or tool arguments/results are exported. No incoming trace context accepted: local root per HTTP request.

```mermaid
sequenceDiagram
  participant C as Client
  participant H as ASGI trace root
  participant J as Journal
  participant A as Agent
  participant L as LLM / Tool
  C->>H: POST /chat/stream
  H->>J: claim (child span)
  H->>A: prepare / memory search
  A->>L: model/tool callbacks
  L-->>A: chunks / results
  A-->>H: first nonblank text
  H-->>C: SSE delta (TTFT)
  H->>J: finish completed
  H-->>C: terminal frame
  Note over H: record duration and outcome
```

TTFT is server monotonic time from ASGI entry to handing first nonblank delta or completed text to ASGI send (for JSON, the complete response). It excludes service frames and is absent when no text was emitted. It is not client-observed network latency. Model TTFT is first nonblank callback token when supplied; not necessarily visible text; provider-internal queue and GPU compute cannot be separated. Request duration ends when ASGI app returns/raises; includes journal and stream handling. HTTP status plus SSE terminal frames distinguish completed, failed, limit, cancelled, incomplete. Incomplete means no observed terminal frame, not proof of cancellation. Replay generates a new trace but keeps original request ID; no new call counters. Errors before journal claim have no request ID, but have trace ID.

Metrics: `empath.requests` counter by route/outcome, `empath.request.duration` histogram ms, `empath.request.ttft` histogram ms (observed only), `empath.agent.calls` counter by model/tool kind, `empath.llm.tokens` counter by direction (reported usage only). Execution summary logs carry request ID, counts and number of usage reports. Missing usage is not zero consumption. Budget counts include rejected attempts; not a billing record. No user/tenant/request identifiers as metric labels. No persistent metric backend; stdout is intended for experiments and can be captured. SDK disabled by default; no-op instruments then. Jaeger stores traces in RAM; local ports only, no UI auth. Use one application lifespan per process because global OTel providers cannot be reset. Do not expose local Jaeger publicly.

## Privacy and gaps
Allowlist of numeric generation settings and model ID from callback invocation parameters. No raw prompts, retrieved text, headers, exceptions, auth tokens, tool payloads, or reasoning. SDK auto-instrumentation of external libraries is not enabled. Metadata is not a fully reproducible anonymized snapshot; prompt version, safe replay snapshots, source/chunk IDs and comprehensive history/checkpointer spans still need implementation. Costs are explicitly unavailable (`pricing_not_configured`); no invented pricing. Usage support depends on provider callback usage_metadata; streaming usage may be missing. Real SDK graph callback propagation, real PostgreSQL and Jaeger export not validated. No request-level token/dollar limit added. No dashboards, persistent traces, or measured load/quality outcomes yet.

## Sources
- https://opentelemetry.io/docs/languages/python/exporters/
- https://www.jaegertracing.io/docs/2.23/getting-started/
- Original MLOps ASSIGNMENT.md section 6 (local source).

## Iteration 11 — NimbusDesk (v0.12.0)

The platform remains a single Empath application with an additional independent HTTP teaching service. Domain code lives in `empath/apps/nimbusdesk`; the factory only binds explicitly configured tools to the authenticated identity. The service reads the original `data/service_state.json` for accounts, regional service status and allowed identities. Its own durable SQLite database stores tickets and immutable proposals; initial tickets are inserted with INSERT OR IGNORE. SQLite is not used for platform memory or RAG. It is a deliberate minimal implementation of the external system, independent of platform PostgreSQL.

```mermaid
flowchart TD
  C[Authenticated client] --> E[Empath HTTP / SSE]
  E --> A[Deep Agents]
  A --> R[Authorized RAG and memory]
  R --> P[(PostgreSQL + pgvector)]
  A --> T[Fixed domain tools]
  T --> H[NimbusDesk HTTP service]
  C --> X[Explicit confirmation endpoint]
  X --> H
  H --> S[(SQLite tickets and proposals)]
  H --> J[Original service_state.json]
  E --> O[OpenTelemetry / Jaeger]
```

### Domain boundaries and contracts

- `get_account()` has no user-controlled identity argument. The external server independently verifies the bearer token and checks the identity against the provided data.
- `get_service_status(service_id)` accepts upload/auth/search; region is derived from the account. The prompt requests get_account first for region-sensitive questions.
- `get_ticket(ticket_id)` checks the owner or same-tenant operator on the external server; forbidden and missing IDs produce identical 404 responses.
- `propose_ticket(service_id, subject, description, priority)` validates enum and length, persists a pending draft, returns its UUID and exact content. It does not create tickets. The agent has no `create_ticket` callable; the actual operation is the explicitly authenticated HTTP confirmation path. This is a deliberate security separation, not a native HITL interruption. Model choice and display of correct draft remain unverified.
- `GET /nimbusdesk/proposals/latest` retrieves the current pending draft directly for UI display. `POST /nimbusdesk/confirm` takes proposal_id and idempotency_key only. It forwards the request through fixed HTTP routes. A user should inspect the draft before confirmation.
- The HTTP client selects a configured bearer token matching the authenticated identity. Token/URL are not in model arguments. TLS is not configured; bind to loopback only. Both processes need matching auth configuration.

### Write protocol

```mermaid
sequenceDiagram
  participant C as Client
  participant A as Empath
  participant N as NimbusDesk
  participant D as SQLite
  C->>A: Chat request to draft
  A->>N: POST /proposals
  N->>D: Invalidate pending draft and store immutable draft
  N-->>A: proposal_id and content
  A-->>C: Draft
  C->>A: POST /nimbusdesk/confirm (proposal_id, key)
  A->>N: POST /tickets/confirm
  N->>D: BEGIN IMMEDIATE; owner/key/state checks
  N->>D: Insert ticket and mark proposal confirmed; COMMIT
  N-->>A: ticket_id (or simulated 503 after commit)
  C->>A: Repeat same proposal_id and key
  A->>N: Same confirmation
  N-->>C: Same ticket_id via Empath
```

Each authenticated identity (tenant, user, role) has at most one pending proposal across all conversations. This is a simplifying choice, not per-dialogue isolation; a new draft supersedes the old one. Confirmed proposals are immutable and remain replayable with the original key. A different key on an already confirmed draft or reuse of a key for another draft returns 409. Owner check, proposal state check, creation and confirmation occur in one SQLite transaction. Concurrent confirmations serialize. No automatic retry of proposal or confirmation; the client repeats with the same key after failure. Domain operations are not yet covered by the platform request journal/deadline, and the fault switch simulates HTTP 503 after commit, not a TCP disconnect. A fresh proposal generated by an injected document can supersede an earlier pending draft but cannot create a ticket. The separate explicit client confirmation boundary is the safety guarantee; the prompt alone is not a guarantee against injection or hallucination.

### Deployment and testing boundaries

Run the domain service in a separate Uvicorn process on loopback port 8001; no container image for it yet. Initial state is copied unchanged from the assignment. The teaching service uses local SQLite transactions and no new external infrastructure. Platform PostgreSQL, pgvector and Jaeger remain as in iteration 10. `httpx` becomes an explicit runtime dependency. Service and HTTP contracts tested via TestClient; actual paid LLM, native tool selection, external network fault and combined Docker environment remain unverified. No source validation beyond prompt-level citations and no complete scenario evaluation yet.
