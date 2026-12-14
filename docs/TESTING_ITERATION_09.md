# Iteration 09 — фактические проверки

Среда: CPython 3.13.5, pytest, FastAPI/TestClient, Pydantic. Команда из корня `pytest -q -rs`. Результат: **78 passed, 7 skipped, 0 failed**. `python -m compileall -q src tests` успешно. 62 предыдущих теста сохранились, 16 новых прошли. Один дополнительный SDK-тест пропущен. Платные вызовы не выполнялись.

| Проверка | Что реально проверено |
|---|---|
| HTTP auth | Неправильный токен не вызывает фабрику, верный передаёт identity, конфигурация fail closed |
| Изоляция | Fake checkpointer: одинаковый UUID при разных user/tenant/role не читает чужую историю; ротация токена сохраняет scope |
| RAG | Mock SQL: параметры отдельно от SQL, public/tenant/operator фильтры перед LIMIT; model tool signature не принимает tenant_id |
| Бюджеты | Прямой вызов callback handler (stub базового класса при отсутствии SDK), счётчики модели/Tools, повторов, input/output |
| Capacity | Отказ второго запроса при лимите, освобождение slot после ошибки |
| Deadline | Асинхронный timeout, HTTP 504, частичный SSE + limit_reached, закрытие итератора |
| Provider errors | Классификация управляемых ошибок 429, 503 и прочих |
| Регрессия | Все ранее проходившие тесты |

## Пропущенные тесты
1. PostgreSQL checkpoint restart: нет EMPATH_TEST_DATABASE_URL.
2. pgvector snapshot + tenant/operator access: нет EMPATH_TEST_RAG_DATABASE_URL (выделенная disposable DB).
3. Реальное применение callback model limit в Deep Agents: SDK отсутствует.
4. Native Skills: SDK отсутствует.
5. Native Subagents: SDK отсутствует.
6. LangChain Tool schema: langchain_core отсутствует.
7. Native Tool cycle: SDK отсутствует.

`uv lock --offline` выполнен, завершился ошибкой: deepagents отсутствует в cache, сеть недоступна. uv.lock не выдуман и не включён. Ruff, pre-commit не проверены; docker, psycopg, Deep Agents и LangChain Core недоступны. Не проверены реальные SQL, SDK callbacks (в том числе наследование субагентами), провайдер, cancellation по сетевому disconnect, нагрузка и стойкость к prompt injection. Имитаторы не доказывают качество ответа.

## Локальная проверка после установки
```bash
uv lock
uv sync --locked
uv run --locked pytest -q -rs
make lint
```
Запустите `make db-up`. Для теста checkpoint можно задать `EMPATH_TEST_DATABASE_URL` на отдельную тестовую БД. Для RAG создайте отдельную одноразовую БД с правами CREATE EXTENSION, установите `EMPATH_TEST_RAG_DATABASE_URL`; тест заменяет содержимое knowledge_chunks, не используйте рабочую БД. Запустите pytest снова. Затем выполните smoke CLI/HTTP на выбранном провайдере и зафиксируйте настоящий callback trace. Прежде чем считать security gate закрытым, добавьте проверку лимитов всех субагентов и инструментов, отмены, сценариев с неподтверждёнными/повторными write actions, хранения статусов и отсутствия утечек. Эти критерии сейчас не закрыты.
