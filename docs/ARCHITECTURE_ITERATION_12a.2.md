# Actual architecture 0.13.2 — Iteration 12a.2

This version adds a local dense embedding provider and opt-in Compose overlay to the application from 12a.1. For the existing component, API, security, journal, checkpoint, tool and domain contracts, see ARCHITECTURE_ITERATION_11.md, ARCHITECTURE_ITERATION_12a.md and ARCHITECTURE_ITERATION_12a.1.md. This describes the implemented code/configuration, not an observed full deployment.

## As-is: 0.13.1 (observed deployment blocker)

```mermaid
flowchart TD
  C[Client] --> E[Empath API / Deep Agents]
  E --> K[ChatMoonshot / Kimi K3 cloud]
  E --> O[OpenAIEmbeddings / cloud]
  S[Seed] --> O
  O -->|HTTP 429 no credits| X[Seed fails; Empath stays Created]
  E --> D[(PostgreSQL / pgvector)]
  E --> N[NimbusDesk HTTP]
  E --> J[Jaeger OTLP]
```

User observed successful dependency resolution, Docker build, healthy PostgreSQL/NimbusDesk and started Jaeger. After fixing duplicate EMPATH_CONFIG, the traceback reached `rag.seed` -> `OpenAIEmbeddings.embed_documents` and OpenAI returned 429 no credits. The Kimi generation path was previously verified through isolated real API, ChatMoonshot and Deep Agents tests, not the full packaged app.

## To-be: implemented 0.13.2 local profile

```mermaid
flowchart TD
  C[Client localhost:8000] --> E[Empath API / Deep Agents]
  E --> M[Model Factory / ChatMoonshot]
  M --> K[Kimi K3 cloud]
  E --> R[RAG / Long-term memory]
  S[Seed] --> F[Embedding factory]
  R --> F
  F -->|local provider, raw UTF-8 strings| B[Private embeddings:8080/v1]
  B --> CPU[BGE-M3 / PyTorch CPU / SentenceTransformer]
  CPU --> W[(embedding_cache volume)]
  R --> D[(PostgreSQL / pgvector)]
  S --> D
  E --> N[NimbusDesk HTTP / SQLite]
  E --> J[Jaeger OTLP]
```

Model Factory and agent graph are unchanged. Existing API/Journaling/Skills/Tools/Subagents contracts and cloud profiles are preserved. `embedding_provider` is independent of model generation. The original OpenAI provider remains the default in old YAML. For the new profile (`configs/nimbusdesk-kimi-local.yml`) the local client sends strings directly instead of using OpenAI-specific tokenization. No Kimi or OpenAI key is passed to the encoder. No hidden fallback to cloud embedding calls. The main dependency list is unchanged (version bump only). A separate Python 3.13.5 service image contains the heavyweight ML dependencies and is built only when the Compose overlay is enabled.

## Local service contract and model identity

- `GET /v1/health`: ready only after lifespan loads the encoder and completes a warmup. Returns `status=ok`, `model`, `revision`, `dimensions`, `encoding_profile`.
- `POST /v1/embeddings`: JSON `{model,revision,input:[str,...]}`; 1–8 nonblank strings, max 4000 chars each. Returns `object:list`, model metadata, ordered indexed embedding rows. This private subset is similar to OpenAI's JSON shape but is not a full OpenAI-compatible API (revision is required; no usage or arbitrary model switching). No user IDs, secrets, or auth tokens included.
- Model: BAAI/bge-m3, pinned commit `9a0624b896d81da7492a910ffa53731274b6cf3d`, dense only (no sparse/ColBERT). See https://huggingface.co/BAAI/bge-m3 and https://huggingface.co/BAAI/bge-m3/tree/9a0624b896d81da7492a910ffa53731274b6cf3d. The latter lists `model.safetensors` (2.27 GB), standard pooling/config/tokenizer files. Download allowlist excludes pickle weights, sparse/ColBERT files and remote code. `trust_remote_code=False`, `local_files_only=True` for loading the downloaded snapshot, `use_safetensors=True`. `HF_HOME` persisted. Startup can access the Hub for weights/cache metadata; no user input is sent to the Hub by the code.
- `encoding_profile=dense-l2-max2048-v1`: L2 normalized dense vectors (1024 floats); max_seq_length=2048 tokens (the base model supports longer sequences). Rare token-dense long input may be truncated; do not silently change this setting without changing the encoding profile and rebuilding vectors. No special query prefixes. One encoder instance, one Uvicorn worker, serialized encode, model batch size 4, client batch size 8, two CPU threads by default. Torch 2.7.1 CPU wheel install for amd64/arm64; verified wheel listings, not runtime. Direct pins in requirements.txt; transitive dependencies not frozen.
- Client: httpx synchronous (existing RAG/memory already execute synchronous operations), 5-second connect and 30-second per-request timeout, no redirects/proxy env/retries; validate metadata and embedding count/order/dimensions/finite nonzero numbers. Calls are traced with `embedding.local` and batch size only. Existing outer RAG/memory spans remain. No raw text or vector values are exported by added traces; safe service error responses omit raw validation input. A lock serializes inference but queue/admission and hard resource limits are not yet production-grade. No guarantee that the current 60-second app deadline suffices under concurrent CPU load. Measure during 12b.

## Deployment startup and failure modes

```mermaid
sequenceDiagram
 participant C as Compose
 participant B as Embeddings
 participant P as PostgreSQL
 participant N as NimbusDesk
 participant S as Seed
 participant E as Empath
 C->>B: build/start; download pinned dense weights into cache
 B->>B: load and warmup on CPU
 B-->>C: GET /v1/health succeeds
 C->>P: start and pg_isready
 C->>N: initialize SQLite and health
 C->>S: after P and B healthy
 S->>B: embed chunks if fingerprint differs
 S->>P: atomically publish compatible index
 S-->>C: exit 0
 C->>E: after seed and dependencies ready
 E->>P: checkpoint and journal setup
 E->>B: local metadata readiness for RAG and memory
```

Jaeger starts independently. Compose project remains `empath`. Existing data volumes `empath_empath_db` and `empath_nimbus_data` remain; new `empath_embedding_cache` caches weights and tokenizer. The local overlay adds dependencies to existing service maps, no host port for the encoder; old `compose.yml` still works without it. Only Empath API, Jaeger UI/OTLP and PostgreSQL host development port are loopback exposed, NimbusDesk/encoder private within shared Compose network. No production TLS or network ACLs between project containers; Docker access implies access to all these services. Local processing avoids sending text to the embedding vendor, but prompts may contain retrieved content sent to Kimi. No production privacy guarantee.

`make up` builds the common image and embedding image if present; 900-second Compose wait window is a config limit, not a guaranteed startup time. First model build/download may require substantial disk, network and VM RAM. Non-root UID/GID 10002 for encoder with cache ownership, no new privileges and dropped Linux caps. Dependency/architecture support and container memory must be checked on the actual Mac. `make embedding-check` invokes a real encoder via its loopback endpoint using synthetic examples; `make health` validates health metadata without paid inference. Seed failures report stage and exception class but not exception text. If seed fails, no dependent Empath startup. No destructive volume reset needed.

## State consistency, migration and rollback

Both `knowledge_chunks.embedding` and `memory_facts.embedding` are PostgreSQL `vector` without typmod dimension. Existing tables support 1536 and 1024 dimensional data. No schema migration or SQL ALTER performed. Legacy fingerprints remain byte-for-byte identical for prior configs. Local fingerprint incorporates provider, encoding profile, model, base URL, dimensions and model revision. RAG revision hashes corpus, fingerprint and scope/chunking. `seed` transaction replaces all chunks only after all vectors are obtained and validated; `search` uses repeatable-read metadata compatibility check before calculating distances. Failed reindex rolls back; previous complete snapshot remains. A successful reindex replaces (not archives) the old snapshot. Memory stores vectors/fingerprint per fact, filters old fingerprints (CASE guards distance), requires explicit owner-authorized `/memory/rebuild` to recreate old live fact vectors. Text/version/ID retained; tombstones untouched. Do not delete database volumes. On rollback use original configuration with its own API key and seed/rebuild. Old checkpoints and journal entries are not re-embedded or erased.

## Testing and unresolved release gates

141 local passed, 9 skipped. See TESTING.md. Mocked encoder HTTP integration is not BGE-M3 inference. No Docker CLI or live DB/SDK in authoring environment. Direct model weights not downloaded; CPU speed, memory, image builds, transitive lock, actual end-to-end Kimi, PostgreSQL mixed-fingerprint migration and usage deduplication not confirmed. Real retrieval metrics and concurrency/load evaluation remain planned for 12b; reproducible image digests and fully locked embedding dependencies, release gate and final report remain 12c. Preserve previous user-provided evidence without conflating it with validation of this archive.
