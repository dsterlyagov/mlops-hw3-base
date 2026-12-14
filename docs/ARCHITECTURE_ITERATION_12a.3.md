# Empath 0.13.3 — Observability Hardening (12a.3)

## Base and boundaries

This iteration starts from the user's uploaded `12a2.zip`, including the resolved `uv.lock` and the corrected native tool test. The user observed 150 passed in Docker on 0.13.2. The archive is sanitized: `.env` is intentionally excluded. No database or application data migration. Preserve named volumes and original Compose project name. Previous architecture is retained in `ARCHITECTURE_ITERATION_12a.2.md` and earlier documents.

## As-is: observed 0.13.2

```mermaid
flowchart TD
  HTTP[HTTP request] --> C[chat.request]
  C --> A[agent.attempt]
  C --> L[llm.call: token counts]
  C --> T[tool.call: no tool name]
  A --> R[rag.search / memory / embeddings]
  L --> J[Jaeger]
  T --> J
```

The user's traces demonstrate token counts and latency. They do not prove all parent links: the supplied filtered JSON omitted some FastAPI spans. The old callback captures the parent before `agent.attempt`. Pricing was deliberately unconfigured. A complex proposal request took 41.858 seconds; the other observed requests were not a benchmark.

## To-be: implemented in 0.13.3

```mermaid
flowchart TD
  HTTP[HTTP request] --> C[chat.request: response TTFT]
  C --> P[agent.prepare: trusted prompt hash]
  C --> A[agent.attempt]
  A --> L[llm.call: usage + estimated cost]
  A --> T[tool.call: name + outcome]
  A --> R[rag.search / embeddings]
  C --> F[journal.finish]
  L --> J[Jaeger OTLP]
  T --> J
  J --> Q[Jaeger v3 read-only exporter]
```

- Capture the attempt's current OTel span when configuring callbacks, rather than at request budget creation. Direct callback parents are used if registered; otherwise the attempt is the fallback. This is not a full native LangGraph span tree: internal RAG spans need not be children of the callback tool span. Streaming has an explicit attempt span too.
- Tool names are derived from callback metadata, preferring `name` and then serialized name; invalid/missing names become `unknown`. Error class only, no exception message. A ToolMessage status of `error` is marked as failed. Arbitrary business error payloads returned as successful tool output are not interpreted as errors.
- Trusted prompt fingerprint is SHA-256 over configured prompt and selected skill files, not user input or retrieved memory. It does not identify all dynamically generated or third-party instructions. `prompt.version` on callback spans. `agent.attempt` is a numeric index. Model parameters appear if available in invocation metadata.
- Cost is opt-in via `EMPATH_LLM_PRICING`. Use normalized LangChain usage details: input includes cache read and cache creation; price each disjoint category. Unknown cache counters cause cost to remain unknown by default. Per-call estimated USD plus partial request summary. No direct billing reconciliation or verification of actual Kimi adapter cache normalization yet. Only short-lived cache rate assumed; other TTLs require separate verification.
- Request TTFT: time from ASGI entry until first non-blank user text SSE event is successfully handed to ASGI send, including journal/authentication/preparation. It is not provider TTFT or client network TTFT. `/chat` measures complete JSON availability; streaming can use the completed message if no delta was emitted. No TTFT for service events alone. Split SSE frames supported. LLM callback TTFT is provider-adapter timing, distinct from request TTFT.
- `empath.jaeger` fetches by service and operation via v3, deduplicates spans and flags missing parents. Output is a metadata projection, not a backup or a statistical benchmark. Jaeger remains volatile; save output when collecting experiments.

No new dependency, service, API endpoint, database schema, embedding model, agent implementation or prompt behavior. A small callback change makes repeated-tool budget keys use the actual callback name (rather than `None` when serialized metadata is absent).
