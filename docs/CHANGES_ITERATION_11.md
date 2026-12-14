# Iteration 10 → 11

| File | Change and rationale |
|---|---|
| `apps/nimbusdesk/contracts.py` | Shared validated proposal and confirmation schemas; forbid extra identity fields. |
| `apps/nimbusdesk/service.py` | Standalone HTTP service, independent authentication, original account/status data, SQLite transaction for proposal supersession and exactly-one ticket per proposal. |
| `apps/nimbusdesk/tools.py` | Fixed routes with trusted identity, bounded HTTP timeout, safe errors; no model-callable confirmation. |
| `config.py`, `agent/factory.py` | Extend existing allowlist and bind domain tools, avoid new registry. |
| `api.py` | Authenticated latest-proposal and confirmation proxy endpoints. |
| `configs/nimbusdesk.yml`, `prompts/nimbusdesk.md` | Application profile with knowledge and personal memory; distinguish evidence, account/status API and drafts. |
| `data/service_state.json` | Unmodified supplied dataset. |
| `tests/test_nimbusdesk.py` | Access, proposal lifecycle, replay, restart, concurrent confirmation, validation. |
| `pyproject.toml` | Version 0.12.0; HTTPX promoted from dev to runtime. |
| `Makefile`, `.env.example`, `.gitignore` | Local service startup, configuration, exclude generated database. |
| docs | Current architecture, historical snapshot, diff, reproducible test results. |

No change to core memory, RAG, request journal, telemetry, or budgets. Domain service persistence deliberately uses SQLite, not another network database. No automatic retry for domain tools. Full deployment, strict output-source validation, real disconnect injection and evaluation remain open.

# Iteration 09c → 10
- `observability.py`: new metadata-only tracing and metrics. ASGI rather than endpoint timer covers authentication, claims and full SSE send lifetime; does not count started frames as TTFT. Batch export keeps HTTP calls separate from trace transmission. Optional SDK; default no-op.
- `api.py`: lifespan setup/shutdown, middleware, request ID correlation, prepare/claim/replay spans, execution summaries and callback cleanup for JSON/SSE. Existing contracts unchanged.
- `reliability.py`: extends existing callback handler without changing budget policy; model/tool start/end/error and first-token measurement. Adds numbered attempt spans. No independent execution loop.
- `rag.py`, `longterm.py`: wrap retrieval/embedding with duration and count only. SQL access predicates and corpus unchanged.
- `journal.py`: wrap terminal persistence with status, no stored response content in trace.
- `compose.yml`, `Makefile`, `.env.example`: optional local Jaeger and trace-up; no database change.
- `pyproject.toml`: version 0.11.0; explicit OTel API, SDK and OTLP HTTP exporter dependencies.
- `tests/test_observability.py`: tests real SDK in-memory export, TTFT without service events, usage and error metadata; no paid calls.
- docs: previous snapshot retained, current architecture and exact source diff added. See TESTING.md for limitations. No automatic capture of sensitive context, no prices assumed, no extra collector or metrics DB.
