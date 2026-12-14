# Iteration 12a — actual testing and acceptance

Environment: CPython 3.13.5, uv 0.10.0. Docker CLI absent. `uv lock` failed: PyPI anyio index request timed out (5 s, no retry). No lockfile fabricated. No paid model calls.

Local `pytest -q -rs`: **108 passed, 9 skipped in 1.54s**. All previous 103 passing tests retained. Five new tests cover static YAML service dependency/isolation contract, wrong index fingerprint, readiness failure, non-generating model metadata request, and separate model result. `python -m compileall -q src tests` passed; Makefile dry-run commands inspected. YAML parsed by test, not Docker Compose schema validation. Ruff/pre-commit not available/verified. No image build, no container health check, no network smoke test or actual PostgreSQL/SDK run. Skips: four DB tests (journal, memory, RAG, longterm), five SDK tests (reliability, skills, subagents, two tools). See TESTING_ITERATION_11.md for preceding test evidence.

## Acceptance on a machine with Docker and internet
1. Configure .env with synthetic identities and model keys; `make lock`, retain lock; `docker compose config --quiet`; `make up`; `make health`; inspect `docker compose ps -a`, seed exit code 0, health and Jaeger.
2. `make test`: disposable test-db; require all SDK and DB integration checks to pass (no unexpected skips). Investigate and fix SDK compatibility before release.
3. Submit authorized JSON and SSE queries, verify real tool calls, RAG citations, trace and model usage. LLM metadata is not inference proof. These manual requests may incur cost.
4. Save a conversation UUID, memory fact and ticket ID. `make seed` twice, ensure no duplicate chunks/tickets; `make down` then `make up` and verify all IDs and data persist. Do not use clean for this test.
5. Simulate unavailable DB, failed seed, incorrect LLM credentials and lost write response; verify expected errors. Check `make health` fails required dependency checks. Check clean only on disposable project data.
6. Commit uv.lock and pin image digests after validation. Document remaining gaps in 12b/12c; do not present these acceptance steps as executed results.
