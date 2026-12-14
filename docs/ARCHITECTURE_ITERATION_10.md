# Empath 2.0 — Architecture as implemented, Iteration 10 (0.11.0)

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
