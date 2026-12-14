# Изменения Iteration 08 → 09 (0.9.0 → 0.10.0)

Цель: создать минимальную серверную границу доверия и ограничить исполнение без собственных агентных графов, DI, ORM, отдельного Auth Service или фиктивных write tools. Предыдущие фактические diff сохранены. Новый [diff](iteration-08-to-09.diff) включает код, конфигурацию и тесты.

| Файл | Изменение и обоснование |
|---|---|
| src/empath/security.py | Новый. Pydantic Identity, env-конфигурация Bearer-токенов, constant-time comparison, безопасная ошибка, namespace checkpoint по identity и UUID. Нет регистрации/OAuth: ДЗ допускает заранее выданные токены. |
| src/empath/reliability.py | Новый. Limits, Budget, deadline, счётчики model/tool, повторов, callbacks и guard capacity. Нет нового AgentRuntime. |
| src/empath/api.py | Auth и limits загружаются в lifespan; до создания агента проверяется Bearer. Scope диалога передаётся в checkpointer и блокировку. JSON и SSE используют один бюджет, безопасные коды ошибок, отмена генератора. SSE подготовка теперь внутри guard; ошибка setup после HTTP-заголовков становится request.failed. |
| src/empath/agent/factory.py | Добавлен опциональный identity, передаётся в tools родителя и субагентов. Выбор LLM, Skills и существующие графы без изменения. |
| src/empath/rag.py | SQL фильтр по trusted tenant/role до Top-K; запрос модели не принимает identity. Seed opt-in для закрытых документов, отдельная ревизия. |
| src/empath/config.py | max_retries должен быть 0; max_tokens 1–8192. Отключаем неконтролируемые повторы SDK. |
| src/empath/llm/factory.py | max_tokens по умолчанию 2000, принудительно max_retries=0. |
| .env.example | Новые параметры auth и budgets, секреты не включены. |
| Makefile | SEED_FLAGS для явного включения закрытых документов. |
| pyproject.toml | Версия 0.10.0, зависимости без изменений. |
| tests/conftest.py | Явный insecure local только для тестового окружения; stub callbacks при отсутствии SDK только в тестах, где нужен HTTP fake. |
| tests/test_security.py | Новый: fail closed, токены, изоляция identity/role, параметризованный SQL, невозможность подмены tool identity. |
| tests/test_reliability.py | Новый: callbacks, счётчики, deadline, capacity, SSE close, provider codes и SDK integration check. |
| tests/test_api.py / test_memory.py | Fake graphs принимают config; тесты учитывают новые HTTP/SSE контракты. |
| tests/test_rag.py | Расширен опциональный тест pgvector для tenant/operator и чужого tenant. |
| README.md / CHANGELOG.md / docs | Актуализированы запуск, история, архитектура, фактические тесты и отложенные требования. |

## Инварианты и обратная совместимость
- CLI, схемы запроса, корпус, демонстрационные Tools/Skills/Subagents, compose и `memory.py` сохранены. HTTP теперь требует явной настройки режима auth. Запуск через старый `.env` без нового параметра завершится ошибкой — намеренный fail-closed.
- Старые checkpoint данные сохраняются, но авторизованный namespace их не читает. Это не миграция диалогов; автоматического переноса данных нет.
- Публичная индексация по умолчанию остаётся прежней. Закрытые документы требуют явного seed-флага; обычный пользователь и локальный CLI не получают чужие данные из поиска.
- Таймаут/ошибка не склеивают новую генерацию с частичным ответом. Повтор пользовательского запроса может пока создать новый запуск; idempotency journal и подтверждение записей не реализованы.
- Лимиты HTTP проверены управляемыми fake-агентами. Реальная совместимость callbacks с Deep Agents не подтверждена. Никаких новых runtime dependencies.

## Следующая работа
Iteration 09b: durable request journal, idempotency/retry и окончательные статусы. Предметные proposals/confirmation и idempotent writes реализовать вместе с NimbusDesk; долгосрочную память выделить в отдельный шаг. Затем Observability. Не объявлять разделы ДЗ закрытыми до интеграционных проверок.
