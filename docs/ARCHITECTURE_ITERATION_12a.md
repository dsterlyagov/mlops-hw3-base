# Actual architecture 0.13.0 — Iteration 12a

## Status and boundaries
The platform/application source from iteration 11 remains unchanged except API version metadata. See ARCHITECTURE_ITERATION_11.md for the full component descriptions, security model, request lifecycle, persistence and domain confirmation contracts. This document adds the deployment view. The following is implemented configuration, not a verified running deployment.

```mermaid
flowchart TD
  Client -->|loopback 8000| Empath
  Empath -->|HTTP 8001| Nimbus[NimbusDesk]
  Empath -->|SQL 5432| DB[(PostgreSQL + pgvector)]
  Empath -->|OTLP 4318| Jaeger
  Empath --> LLM[External model and embeddings]
  Seed --> DB
  Seed --> LLM
  DB --> V1[empath_db volume]
  Nimbus --> V2[nimbus_data volume / SQLite]
  Tests --> TDB[(Disposable test-db)]
```

## Image and processes
One production image contains Python 3.13.5, uv 0.10.0, locked runtime dependencies and source/configuration/data. The runtime is UID/GID 10001, has no added Linux capabilities, uses no-new-privileges and one Uvicorn worker to preserve process-local guards. The lock-export target is separate from runtime and can create a lock without host Python. The test target adds dev dependencies and tests; it does not receive production credentials. Source remains at /app/src so the existing ROOT path calculation works with editable install. No host .env or SQLite files are copied. Runtime commands invoke installed binaries, avoiding uv resolution at startup.

## Startup sequence
```mermaid
sequenceDiagram
 participant C as Compose
 participant P as PostgreSQL
 participant N as NimbusDesk
 participant S as Seed
 participant E as Empath
 C->>P: start and pg_isready
 C->>N: start and health / initialize SQLite
 C->>S: after PostgreSQL healthy
 S->>P: atomically seed index if revision differs
 S-->>C: exit 0
 C->>E: after seed success and NimbusDesk healthy
 E->>P: checkpoint and journal setup
 C->>E: readiness probe (API, DB/index, NimbusDesk)
```
Jaeger starts independently. `make health` additionally probes its UI and LLM model metadata. Seed defaults to public only, restricted corpus needs explicit opt-in. The seed does not modify tickets. An incompatible index fingerprint fails readiness. This is a bounded best-effort probe, not a full query through the embedding model or end-to-end verification of the LLM. Failures do not expose credentials or raw exception contents. Long-term facts table is initialized by existing lazy operations. Failed seed prevents dependent app startup.

## State and network
PostgreSQL stores checkpoint, journal, knowledge and memory tables; SQLite stores tickets/proposals on its own volume. Jaeger is ephemeral. Explicit Compose project name `empath`; old directory-derived volumes need deliberate migration. Only loopback ports 8000, 5433, 16686 and 4318 are exposed. Internal DNS names replace localhost in container configuration. All application services share Compose network, not a production network boundary. NimbusDesk receives only authentication configuration, not LLM keys. Seed and Empath consume .env; Docker access implies access to container environment. No TLS or secret manager. Cloud endpoints and embeddings can be configured independently; nimbusdesk-local.yml changes only chat provider.

## Tests and release boundaries
The test profile uses a separate pgvector database on tmpfs and no production volume or environment file. Its credentials are fixed test-only values. Existing DB integration tests use this isolated database; actual execution still pending. Model integration tests use fake controlled models. No automatic paid calls. `make down` preserves app data; `make clean CONFIRM=yes` deletes only this named project's volumes. Lock unavailable in current environment; first online `make up` resolves it, thereafter builds enforce it. Base image tags are not immutable digests; pgvector major tag is mutable. Need real Compose smoke test, SDK tests without skips, image digest pins and committed lock before declaring reproducible release. Evaluation/load/release remain 12b/12c.
