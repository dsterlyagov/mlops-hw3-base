# Iteration 09b — фактические проверки

CPython 3.13.5, `pytest -q -rs`: **85 passed, 8 skipped, 0 failed**. 78 ранее проходивших тестов и 7 новых. Новые проверки: replay JSON, payload conflict, SSE replay + cross-transport, failed replay refusal, running conflict + scope, invalid key, read-only retry + no stateful retry, failed SSE. Некоторые проверки объединены в одном тесте. Реальный провайдер не вызывается.

## Пропущено
- PostgreSQL journal reopen и checkpoint restart: нет `EMPATH_TEST_DATABASE_URL`.
- pgvector: нет выделенной disposable БД.
- 5 SDK проверок: отсутствуют Deep Agents / LangChain Core.

## Запуск
```
uv lock
uv sync --locked
uv run --locked pytest -q -rs
EMPATH_TEST_DATABASE_URL=postgresql://empath:empath_local@127.0.0.1:5433/empath uv run --locked pytest -q tests/test_journal.py -rs
```

PostgreSQL SQL, concurrency across workers, live network disconnect, DB commit loss and hard crash not verified. Real LLM, SDK callback propagation, Ruff, pre-commit and lockfile not verified. No actual network fault injection outside fake test models. Existing skipped checks and their details retained in TESTING_ITERATION_09.md.
