# Testing 12a.1

Command: `PYTHONPATH=src python -m pytest -q -rs -p no:cacheprovider`

Python 3.13.5: 120 passed, 9 skipped in 1.34s. Four skipped database tests (journal, longterm, memory, RAG); five skipped SDK tests (reliability, skills, subagents, two tools tests). New tests use mocks. Docker, Ruff, dependency locking and actual adapter execution not verified in this environment.
## Iteration 12a.1 — Moonshot (0.13.1)

Select `EMPATH_CONFIG=configs/nimbusdesk-kimi.yml` in `.env`, set `KIMI_API_KEY`, and retain `KIMI_MODEL=kimi-k3`, `KIMI_BASE_URL=https://api.moonshot.ai/v1`, `KIMI_REASONING_EFFORT=low`. The profile still requires `OPENAI_API_KEY` and `EMBEDDING_MODEL=text-embedding-3-small` for RAG and long-term memory. `LLM_MODEL` is not used by this profile. Set valid authentication tokens and database settings as before. Run `make lock` (also when upgrading an existing lock), `make up`, `make health`. If switching a running deployment, use `make up`, not merely `make restart`, so Compose applies the changed environment and image. No volume deletion needed when embeddings are unchanged.

The `moonshot` provider selects the external `langchain-moonshot` ChatMoonshot adapter; no custom model wrapper. Only low/high/max reasoning effort is allowed; defaults to low. Existing timeout, max_tokens and zero retries remain. Compose already passes `.env` to seed and empath; image tags updated. Metadata probe uses GET /models and checks the requested ID. NimbusDesk, graph, memory, RAG and embedding factory unchanged. The external package range >=0.1.0,<1 must be resolved together with the existing runtime dependencies; exact versions of the user's successful smoke test were not captured.

User-provided terminal evidence: raw API generation, tool roundtrip and SSE passed; ChatMoonshot invoke/tool roundtrip passed; Deep Agents async invoke and message streaming passed with a fake get_account tool. These were isolated tests, not the packaged application. Local package regression: 120 passed, 9 skipped, Python 3.13.5. New tests mock the adapter constructor and HTTP metadata endpoint; no live credentials used. Full Docker deployment, PostgreSQL checkpoints with Kimi, streaming usage deduplication (API emits usage twice), dependency resolution and native SDK tests remain unverified. No lockfile generated. No actual provider prices or performance claims.
