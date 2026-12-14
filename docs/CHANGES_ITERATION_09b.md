# Изменения Iteration 09 → 09b (0.10.0 → 0.10.1)

| Файл | Изменение и обоснование |
|---|---|
| src/empath/journal.py | Новый. Journal с PostgreSQL через psycopg и локальным in-memory режимом. INSERT ON CONFLICT резервирует ключ атомарно. Сохраняет статус и только полный ответ. Scope из доверенной identity. |
| src/empath/api.py | Lifespan инициализирует журнал. Оба chat endpoints резервируют ключ до исполнения. JSON сохраняет ответ до возврата; SSE до message.completed. Replay не вызывает модель. GET /requests/{request_id}. Cancellation shield для записи статуса. |
| src/empath/reliability.py | Opt-in retry для stateless read-only JSON; общий Budget, bounded exponential backoff. Не повторяет stateful или SSE граф. |
| tests/test_journal.py | HTTP replay, конфликт payload, cross-transport replay, отказ повтора failed, scope, running conflict, validation, transient retry, failure SSE, PostgreSQL reopen (opt-in). |
| pyproject.toml | 0.10.1; явная зависимость anyio (уже транзитивная зависимость FastAPI). |
| .env.example / README.md | Описание журнала, replay и retry. |
| docs/ | Актуальная архитектура, проверки, снимки 09 и фактический diff. |

Agent factory, модельные адаптеры, config schemas, memory, RAG, Skills, Tools и Subagents не изменялись. Новых сервисов нет. Diff: [iteration-09-to-09b.diff](iteration-09-to-09b.diff). Предыдущая документация сохранена.
