# Testing 12a.2 — local evidence and required deployment checks

## Actual executed regression suite

Command: `python -m pytest -q -rs -p no:cacheprovider` in extracted project directory, CPython 3.13.5. The previous archive independently reran at 120 passed, 9 skipped (1.32s). Current suite 141 passed, 9 skipped (1.27s). Python `compileall` succeeded for src, embedding_service, tests. Local FastAPI test routes were exercised with fake encoder; no actual weights, API calls or credentials used. The output follows:

```text
............................s........................................... [ 48%]
.s........s..................s...........s...............s...........s.. [ 96%]
....ss                                                                   [100%]
=========================== short test summary info ============================
SKIPPED [1] tests/test_journal.py:122: EMPATH_TEST_DATABASE_URL not configured
SKIPPED [1] tests/test_longterm.py:131: Dedicated disposable pgvector database required
SKIPPED [1] tests/test_memory.py:89: EMPATH_TEST_DATABASE_URL not configured
SKIPPED [1] tests/test_rag.py:77: Dedicated disposable pgvector database required
SKIPPED [1] tests/test_reliability.py:112: could not import 'deepagents': No module named 'deepagents'
SKIPPED [1] tests/test_skills.py:69: could not import 'deepagents': No module named 'deepagents'
SKIPPED [1] tests/test_subagents.py:89: could not import 'deepagents': No module named 'deepagents'
SKIPPED [1] tests/test_tools.py:43: could not import 'langchain_core.tools': No module named 'langchain_core'
SKIPPED [1] tests/test_tools.py:50: could not import 'deepagents': No module named 'deepagents'
141 passed, 9 skipped in 1.27s
```

New 21 cases cover config validation (including absence of OpenAI key), profile identity, legacy fingerprint compatibility, revision changes, actual HTTP route/client integration via TestClient and fake encoder with batches, wrong metadata/count/index/dimension/type/zero vectors, validation redaction, inference error redaction, overlay and readiness, safe deployment diagnostics. Existing RAG and memory integration tests were extended for transition to different dimensions but remain skipped here. Four DB tests and five SDK tests were skipped (see exact output). Test-stage Dockerfile now includes compose config and embedding source; test image still requires actual build verification.

## On the user's Mac (not yet executed for 12a.2)

1. Stop old stack without `-v`, retain volumes/password/auth. Select overlay and profile (README); inspect `docker compose config --services`.
2. `docker compose up -d --build --wait --wait-timeout 900 embeddings`; `docker compose ps -a`; inspect `docker compose logs --tail=100 embeddings`. Verify actual model download and warmup on host architecture, non-root cache access and CPU inference.
3. `make embedding-check`: finite unit-length vectors, dimension 1024, matching model revision/encoding profile, count=3; two cosine values reported. Related score should usually exceed unrelated, but this single example is not a retrieval evaluation.
4. `make lock`, `make up`, `docker compose ps -a`, `make health`: seed exits 0; `rag_embeddings`, `memory_embeddings`, index, Empath, NimbusDesk and Jaeger checks true; llm_metadata separate.
5. Authenticated chat and SSE queries against NimbusDesk; verify expected account, relevant public corpus source, no unauthorized sources. Check Jaeger spans and no duplicate token accounting. Repeat with persistent conversation ID and restart. Save/retrieve/rebuild fact per owner; verify old incompatible fact hidden until rebuild, tombstones unaffected. `make test` executes actual PostgreSQL/SDK integration tests against disposable DB; report failures/skips. Do not delete real volumes.
6. Repeat `make seed` unchanged, verify same revision; confirm cache persisted across ordinary down/up. Use dedicated disposable test DB for actual mixed-dimension transition test. Measure p50/p95 embedding duration, TTFT and concurrency in evaluation iteration, not here.

## Not verified here

Docker CLI unavailable in authoring environment. No container image build, dependency installation for embedding image, resolved transitive dependencies, `uv.lock`, BGE-M3 weights, CPU architecture runtime, memory consumption, real retrieval quality, actual PostgreSQL mixed-dimension migration, full Kimi application or live telemetry. Prior user terminal verifies 12a.1 Docker build and raw Kimi/Deep Agents tests but not this release. No claim of production readiness. No Ruff executable available. Preserve and inspect generated app lock, pin image digests and encoder transitive dependency lock before release.
