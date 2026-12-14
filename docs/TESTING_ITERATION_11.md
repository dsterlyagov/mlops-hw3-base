# Iteration 11 — actual test run

CPython 3.13.5; from project root:

```bash
PYTHONPATH=src python -m pytest -q --disable-warnings
```

```text
.......................s...........s........s..................s........ [ 64%]
...s...............s...........s......ss                                 [100%]
103 passed, 9 skipped in 1.64s
```

Six new tests use real SQLite and FastAPI TestClient. They cover authentication, account/region, cross-tenant and same-tenant ticket permissions, proposal supersession, identity-field rejection, unchanged-key replay, key conflict, concurrent confirmation, persistence across recreated service, post-commit HTTP 503, and fixed tool contracts. TestClient uses ASGI in-process, not TCP. Tool transport is mocked in the tool contract test. The 9 previously skipped tests require missing SDK or a real PostgreSQL/pgvector environment. Real model selection, actual network interruption, source correctness, complete container deployment, uv.lock and Ruff/pre-commit remain unverified.

## Previous run

# Iteration 10 — actual test run

CPython 3.13.5; pytest -q -rs
```
.......................s...........s........s............s...........s.. [ 67%]
.............s...........s......ss                                       [100%]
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
97 passed, 9 skipped in 1.51s
```

compileall passed. Real OpenTelemetry in-memory spans tested; Docker unavailable, no Jaeger/LLM/Postgres end-to-end. Offline uv lock failed (anyio missing in cache). Ruff/pre-commit not run. No load measurements or cost estimates.
