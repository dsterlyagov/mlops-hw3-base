# Testing 12a.3

## Evidence from the user's 0.13.2

Real macOS Docker deployment, health checks, Kimi, local BGE-M3, memory lifecycle, ticket proposal/confirmation/replay, and Jaeger traces were observed in the conversation. After the user's numeric test fix: `150 passed in 1.49s` (no skipped). This is not a test result for 0.13.3.

## Executed on 0.13.3 in the authoring environment

Python 3.13.5; local environment (not the locked Docker environment). `uv lock --check --offline` succeeded and resolved 98 packages. `python -m compileall -q src tests embedding_service` succeeded. The local suite had 146 passed, 9 skipped; five additional tests vs 0.13.2. Actual output:

```text
.............................s.......................................... [ 46%]
..s........s......................s...........s...............s......... [ 92%]
..s......ss                                                              [100%]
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
146 passed, 9 skipped in 1.57s
```

## Required acceptance on MacBook

1. Copy your rotated `.env` locally, retain existing database password and identity configuration as appropriate. Never upload secrets. Verify lock with `uv lock --check --offline` if uv is installed. `make test`: target 155 passed, zero skipped; this is an expectation, not an achieved result.
2. `make up`, `make health`. Use existing Compose volumes; do not use `make clean` or `down -v`. Make a fresh tool/RAG chat and a streaming chat. Confirm SSE final response and completion.
3. Export trace projection: `uv run --locked python -m empath.jaeger --operation 'POST /chat' --hours 1 > /tmp/empath-chat-133.json`; repeat with `POST /chat/stream`. If uv is unavailable locally: `docker compose exec -T empath python -m empath.jaeger --url http://jaeger:16686 --operation 'POST /chat' --hours 1`.
4. Check new tool spans for `tool.name` and `tool.outcome`; ensure model/tool parents are present in complete traces, not just a filtered subset. Old 0.13.2 traces may coexist; select a fresh request ID. Validate that no raw prompts, tool args or private data appear in new custom telemetry.
5. Set opt-in pricing as in `.env.example` and recreate Empath. Confirm token counters and cost status. Verify cache detail presence and compare actual normalized usage with provider response/billing. Unknown cost is not zero. Check for duplicate usage reporting in SSE. Pricing estimates must not be used as verified invoice totals before this check.
6. Streaming TTFT: positive and no larger than total latency for successful nonempty stream. For failure before any visible text, no TTFT. Compare server-side measurement against independent client SSE timing in next iteration.
7. Complete separate cross-tenant/user isolation and concurrent confirmation checks. Evaluation, load, release gate and aggregated percentiles are deferred.

## Limits

No Docker daemon, real Kimi API, dedicated pgvector database or installed Deep Agents in authoring environment. No claim that 0.13.3 passed full Docker tests. Jaeger v3 export tested on synthetic JSON only; user's v3 endpoint is known to respond but new Python client is not yet verified against it. Tool metadata callback tested with stub, not native SDK here.
