# Changes 12a.1 → 12a.2 (0.13.2)

## Trigger and decisions

The previous Mac deployment reached `rag.seed` and failed due to OpenAI 429 no credits. Use BGE-M3 locally for both retrieval and explicit long-term memory; keep Kimi K3 as the generation model. Choose a separate service rather than importing torch into the API process: independent build and weights cache, no GPU requirement, no changes to agent runtime. Choose opt-in `compose.embeddings.yml` rather than forcing every OpenAI deployment to download weights. Use direct HTTP for local raw strings rather than OpenAI tokenization. The new endpoint is intentionally a small private contract, not a generic OpenAI server. Keep original configs and fingerprints intact. All choices preserve existing application logic where possible.

| File | Change and rationale |
|---|---|
| `src/empath/config.py` | Adds `embedding_provider` (`openai` default / `local`), nullable `api_key_env`, `model_revision` and validation. Local requires no key, pinned 40-char revision and HTTP(S) `/v1` URL without userinfo/query/fragment. Existing cloud settings remain valid. Encoding profile constant identifies normalization/truncation semantics. |
| `src/empath/embeddings.py` (new) | HTTP client, bounded batches, timeouts, disabled retries/proxy redirects, raw strings; validates metadata, response count/order, dimension/finite/nonzero values; no fallback. Adds metadata-only `embedding.local` span and batch size. |
| `src/empath/rag.py` | Selects local client only for the local provider; existing OpenAI path unchanged. Fingerprint includes provider/revision/encoding profile for local, preserves legacy representation for OpenAI. Atomic seed and authorized retrieval unchanged. `longterm.py` imports the same factory/fingerprint and needs no source change. |
| `configs/nimbusdesk-kimi-local.yml` (new) | Generation = unchanged Kimi profile; RAG and memory = fixed BGE-M3, 1024, internal URL and pinned revision, `api_key_env: null`. Prevents accidental paid fallback and removes OpenAI env requirements. |
| `embedding_service/server.py` (new) | Private FastAPI contract, CPU encoder loaded and warmed up in lifespan, pinned dense safetensors download, no remote code, normalized embeddings, 2048 token limit, serialized encode. Safe errors do not echo user input. |
| `embedding_service/Dockerfile`, `requirements.txt`, `.dockerignore` (new) | Separate non-root Python 3.13.5 CPU image; choose amd64 CPU index or arm64 CPU wheel; direct dependency pins, no LLM credentials, reusable weight cache, avoid copying local secret files. |
| `embedding_service/smoke.py` (new) | Synthetic actual-model health and vector/norm sanity check plus two reported cosine similarities. Not a benchmark or unit-test substitute. |
| `compose.embeddings.yml` (new) | Opt-in overlay adds encoder container, health gate and persistent `embedding_cache`, dependencies for `seed` and `empath`. Does not expose host port. No changes to existing DB/NimbusDesk volume names. |
| `.env.example` | Shows overlay and profile selection; avoid duplicate active EMPATH_CONFIG. |
| `Makefile` | Build embedding image only if overlay active; wait window 900 seconds; seed starts healthy encoder if required; new `make embedding-check`. Existing targets preserved. |
| `src/empath/deployment.py` | Local RAG/memory health metadata checks, safe stage and exception-type logging instead of generic diagnostic. Original external model metadata behavior unchanged. |
| `Dockerfile` | Test stage includes Compose YAML and encoder source so static/API tests work inside container without ML dependencies. Production stage unchanged. |
| `pyproject.toml`, `src/empath/api.py`, `compose.yml` | Version and image tags 0.13.2; main app dependency constraints unchanged. |
| `tests/test_local_embeddings.py` (new) | 21 test cases: profile, local validation, old/new fingerprints, API/client mock roundtrip, batching, contract errors, safe service errors, overlay, readiness, diagnostic redaction. |
| `tests/test_rag.py`, `tests/test_longterm.py` | Existing optional PostgreSQL integration tests extended with vector dimension/fingerprint transition and rebuild assertions. Skipped locally because no database. |
| `README.md`, `CHANGELOG.md`, `docs/*` | Current runbook, architecture as-is/to-be, migration/rollback, exact test output, diff, retained prior iteration docs/specifications. |

## Unchanged boundaries

Deep Agents, LLM Factory, ChatMoonshot, tool definitions, Skills, Subagents, request/confirmation contracts, authorization, journal, conversation checkpoints, PostgreSQL schema, data corpus, NimbusDesk SQLite and agent prompts unchanged. No extra app dependencies. All prior profiles continue to require their own original model/embedding keys. No automatic upgrade of old fact vectors; owner rebuild needed. RAG snapshots atomically reindexed. No support for sparse embeddings or reranking in this iteration. No hard service network isolation or production scaling. Full Docker run, lock resolution, resource measurements, real BGE-M3 inference and retrieval benchmark pending.
