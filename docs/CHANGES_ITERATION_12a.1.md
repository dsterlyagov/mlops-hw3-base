# Changes 12a → 12a.1

- config.py: add Moonshot provider with required endpoint and provider-specific reasoning effort allowlist; retain other providers' validation.
- llm/factory.py: lazy import ChatMoonshot, default low effort; preserve timeout, output limit and disabled retries.
- configs/nimbusdesk-kimi.yml: independent generation credentials; keep existing embedding settings and domain tools.
- deployment.py: list endpoint metadata check, based on the successful user API probe.
- pyproject.toml: add external adapter dependency and bump version; api.py and compose.yml: align version metadata and image tags. Existing env_file is sufficient.
- .env.example: document Kimi settings without secrets.
- tests/test_kimi.py: twelve parameterized checks for factory, validation, profile, credentials and model listing.
- README, CHANGELOG and architecture: document configuration, evidence and limitations. Preserve prior docs and diffs.
## Iteration 12a.1 — Moonshot (0.13.1)

Select `EMPATH_CONFIG=configs/nimbusdesk-kimi.yml` in `.env`, set `KIMI_API_KEY`, and retain `KIMI_MODEL=kimi-k3`, `KIMI_BASE_URL=https://api.moonshot.ai/v1`, `KIMI_REASONING_EFFORT=low`. The profile still requires `OPENAI_API_KEY` and `EMBEDDING_MODEL=text-embedding-3-small` for RAG and long-term memory. `LLM_MODEL` is not used by this profile. Set valid authentication tokens and database settings as before. Run `make lock` (also when upgrading an existing lock), `make up`, `make health`. If switching a running deployment, use `make up`, not merely `make restart`, so Compose applies the changed environment and image. No volume deletion needed when embeddings are unchanged.

The `moonshot` provider selects the external `langchain-moonshot` ChatMoonshot adapter; no custom model wrapper. Only low/high/max reasoning effort is allowed; defaults to low. Existing timeout, max_tokens and zero retries remain. Compose already passes `.env` to seed and empath; image tags updated. Metadata probe uses GET /models and checks the requested ID. NimbusDesk, graph, memory, RAG and embedding factory unchanged. The external package range >=0.1.0,<1 must be resolved together with the existing runtime dependencies; exact versions of the user's successful smoke test were not captured.

User-provided terminal evidence: raw API generation, tool roundtrip and SSE passed; ChatMoonshot invoke/tool roundtrip passed; Deep Agents async invoke and message streaming passed with a fake get_account tool. These were isolated tests, not the packaged application. Local package regression: 120 passed, 9 skipped, Python 3.13.5. New tests mock the adapter constructor and HTTP metadata endpoint; no live credentials used. Full Docker deployment, PostgreSQL checkpoints with Kimi, streaming usage deduplication (API emits usage twice), dependency resolution and native SDK tests remain unverified. No lockfile generated. No actual provider prices or performance claims.
