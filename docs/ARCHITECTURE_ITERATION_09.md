# Empath 0.10.0 — Iteration 09: Security & Reliability (foundation)

## Границы реализации
Одно приложение Python 3.13, CLI, FastAPI, Deep Agents, LangGraph, PostgreSQL + pgvector. Сохраняем нативный агентный цикл. Новые модули только `security.py` и `reliability.py`. CLI — доверенный локальный инструмент разработки, без доступа к закрытым данным через RAG; HTTP — граница аутентификации и бюджетов. Не является production-ready. Предыдущий снимок: [Iteration 08](ARCHITECTURE_ITERATION_08.md), более ранние снимки сохранены. Долгосрочные требования в `specifications/` не являются утверждением об их реализации.

```mermaid
flowchart TD
    Client --> HTTP[FastAPI JSON / SSE]
    HTTP --> Auth[Bearer authentication]
    Auth --> Identity[Trusted user / tenant / role]
    Identity --> Guard[Capacity + conversation guard]
    Guard --> Budget[Request budget / deadline]
    Budget --> Factory[Agent Factory]
    Factory --> DA[Deep Agents / LangGraph]
    Budget -. callbacks / recursion limit .-> DA
    DA --> Models[Cloud or compatible LLM]
    DA --> CP[Optional checkpoint saver]
    Identity -. scoped thread key .-> CP
    DA --> Tools[Configured tools and skills / subagents]
    Tools --> Search[search_knowledge]
    Identity -. server closure .-> Search
    Search --> SQL[Parameterized access predicate before Top-K]
    SQL --> DB[(PostgreSQL + pgvector)]
    CP --> DB
    CLI --> Factory
    Seed[Trusted seed CLI] --> DB
```

## Компоненты
| Файл | Ответственность |
|---|---|
| `main.py` | Доверенный локальный CLI, stateless, публичный retrieval |
| `config.py` | Валидирует YAML, переменные среды, провайдера, Tools/Skills/Subagents, RAG, параметры модели |
| `llm/factory.py` | OpenAI или OpenAI-compatible; передаёт max_tokens (2000 по умолчанию), отключает SDK retries |
| `agent/factory.py` | Собирает нативный граф; передаёт идентичность в closure поискового Tool родителя и субагентов |
| `api.py` | JSON и SSE, ошибки, request_id, жизненный цикл checkpointer, ограничения HTTP |
| `schemas.py` | Строгий запрос prompt/conversation_id и JSON-ответ |
| `security.py` | Загрузка токенов из env, сопоставление доверенной идентичности, namespace checkpoint |
| `reliability.py` | Валидация лимитов, deadline, счётчики и callbacks, capacity guard |
| `memory.py` | AsyncPostgresSaver и блокировка диалога в одном процессе |
| `rag.py` | Индексация и retrieval с параметризованными фильтрами |
| `tools/example.py` | Чистая функция calculate_sum |

## Аутентификация и namespace
HTTP стартует только при наличии валидного `EMPATH_AUTH_TOKENS` либо явном `EMPATH_INSECURE_LOCAL=1`. Токены — секреты из окружения, не идентификаторы пользователя. Длина минимум 24 ASCII-символа без пробелов; необходимо генерировать криптографически случайные токены (проверка длины не гарантирует энтропию). Формат JSON: ключ — токен, значение — user_id, tenant_id, role (`user`/`operator`). Если заданы оба режима, токены имеют приоритет. Неправильная конфигурация останавливает запуск; отсутствующий или неверный Bearer → 401, без создания агента. `/health` публичный liveness. Тело запроса не принимает identity. Внутренний объект Identity frozen; он передаётся из сервера в фабрику. Нельзя принимать решение об авторизации из сообщения пользователя, Skill, Tool-аргумента или LLM.

В авторизованном режиме внутренний thread_id = `auth-v1:` + SHA256(JSON-массив [tenant_id, user_id, role, conversation_id]). UUID клиента не является ключом checkpoint сам по себе. Один и тот же UUID с иной идентичностью ведёт к другому пустому thread, а не к чужой истории (не 403). Ротация токена с прежней идентичностью не меняет thread. Смена роли меняет namespace: безопасное разделение привилегированной истории, но история не переносится. Старые неавторизованные checkpoints не мигрируются автоматически; остаются в БД. Нет реестра владельцев и списка диалогов. Это namespace-изоляция, не полноценная система управления доступом к объектам. Локальный режим сохраняет прежнюю схему UUID и не допускается для чувствительных данных. Не смешивать локальные и реальные данные, не открывать API в интернет.

## RAG
Корпус и алгоритм чанкинга прежние (800 символов, overlap 100), 27 записей, 22 действующих последних версии, из них 19 public, 2 tenant, 1 operator. `make seed` по умолчанию индексирует только public. `make seed SEED_FLAGS=--include-restricted` явно разрешает индексацию закрытых документов, поэтому их тексты будут переданы embedding-провайдеру: только синтетические данные ДЗ или согласованный доверенный провайдер. Режим входит в revision SHA256, смена режима перестраивает индекс атомарно. Для реальных данных отдельно проверять требования обработки и хранения у embedding/LLM-провайдеров.

| Identity | SQL допускает |
|---|---|
| отсутствует (CLI/локальный режим) | public AND tenant_id IS NULL |
| user Aurora | public + tenant Aurora |
| operator Aurora | public + tenant Aurora + operator Aurora |
| user Borealis | public + tenant Borealis |

Условия добавляются до сортировки и LIMIT. tenant_id — параметр SQL, не фрагмент строки из модели. LLM получает только query-аргумент инструмента; нет параметров tenant/role/SQL/URL. Прикладные Tools перечислены серверной конфигурацией; встроенные инструменты Deep Agents пока не фильтруются отдельной политикой. Контекст ограничен сериализованным списком источников в символах. Ответ с citation и игнорирование инструкций внутри документа пока контролируются промптом, не проверкой результата. Текст уже извлечённых документов может остаться в checkpoint при последующем изменении корпуса: инвалидации исторических фрагментов пока нет. Нет постфильтрации текста LLM.

## Reliability: контракт HTTP
`EMPATH_LIMITS` — JSON с проверяемыми полями. Значения по умолчанию:
| Параметр | Значение | Где применяется |
|---|---:|---|
| timeout_seconds | 60 | абсолютный монотонный deadline HTTP-обработки |
| max_concurrency | 8 | общее число активных HTTP-запросов в одном процессе |
| max_steps | 32 | recursion_limit LangGraph, не эквивалент числу всех вызовов |
| max_model_calls | 12 | callbacks на старте модели |
| max_tool_calls | 16 | callbacks на старте tool |
| max_repeated_tool_calls | 3 | одинаковое имя + строковое представление входа |
| max_input_chars | 120000 | приближённая длина представления сообщений/промптов каждого вызова |
| max_output_chars | 12000 | финальный ответ или накопленные публичные SSE-дельты |

Callbacks имеют `raise_error=True`; счётчики общие для одного HTTP-запроса, синхронизированы Lock, не глобальны. Требуется интеграционно доказать, что все вызовы SDK и субагентов действительно наследуют callbacks, что они прерывают исполнение перед эффектом, и что лимиты не теряются на внутреннем middleware. Проверка счётчиков не заменяет серверную авторизацию операции записи. Невалидные tool calls, не дошедшие до старта tool, могут не считаться; recursion_limit и deadline остаются дополнительными ограничениями. Повтор определяется по наблюдаемому строковому входу, не семантическому равенству. `max_input_chars` не учитывает все tool schemas/служебные токены; не токенный или денежный бюджет. `max_tokens` передаётся провайдеру на один вызов (настраиваемый диапазон 1–8192), не совокупный лимит. SDK retries отключены, автоматический retry 429/5xx ещё не реализован: запрос завершает ошибкой, никакой незаметной повторной генерации. Embedding timeout 30s, SQL connect/statement timeout сохранены из Iteration 08.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI
    participant P as Auth / guard / budget
    participant G as Agent graph
    participant R as RAG tool
    C->>A: Bearer + prompt + optional conversation UUID
    A->>P: authenticate, namespace, capacity, deadline
    P-->>A: trusted Identity
    A->>G: invoke/stream with request-local callbacks
    G->>P: model/tool start checks
    G->>R: query (identity bound by server)
    R-->>G: allowed source fragments
    alt success
        G-->>A: final message / deltas
        A-->>C: response / completed
    else failure or limit
        A-->>C: safe error / request.failed
    end
    Note over A,P: release guards in finally
```

| Ошибка | JSON | SSE после начала |
|---|---|---|
| неверный запрос | 422 | до начала потока |
| неверный Bearer | 401 | до начала потока |
| занятый диалог | 409 | conversation_busy при гонке |
| capacity exceeded | 429 | server_busy при гонке |
| timeout / лимит | 504 | limit_reached |
| provider 429 | 429 | provider_rate_limit |
| provider 5xx | 503 | provider_unavailable |
| другое | 502 | agent_error |

В SSE каждый `anext` получает остаток абсолютного дедлайна, без переноса timeout через yield. Поток закрывается через aclosing, CancelledError пробрасывается. Ошибка подготовки может дать только request.failed (без started). При прерванном потоке клиент не должен фиксировать черновые дельты как завершённую реплику, автоматического replay нет. Таймаут не гарантирует остановку синхронной работы в threadpool или вычислений на удалённом провайдере. Не проверены реальный сетевой disconnect, отмена JSON при disconnect и фактическое прекращение инференса. Capacity/guard только в одном процессе, один worker. Отдельного долговременного request journal и состояния отменённых ответов нет.

## Следующие требования (не реализованы)
- Постоянная запись запроса/реплик, idempotency_key со scope и проверкой совпадения payload, политика повторов и отмены, восстановление после обрыва.
- Долговременная семантическая память пользователя с CRUD и версиями, проверка актуальности, восстановление индекса.
- Предметный HTTP-сервис NimbusDesk, account/status/ticket tools, серверная проверка владельцев, proposal/confirmation и идемпотентное создание обращения. Пока записывающих предметных инструментов нет; не создавать фиктивные заглушки.
- Полный общий токенный бюджет, стоимость, обработка сбоев/retry, интеграционный контроль tool limits и prompt injection, read-only skills/строгие разрешения на встроенные tools.
- Трассировка, evaluation, release, реальный LLM, воспроизводимый lockfile.

Ссылки для проверки SDK: https://reference.langchain.com/python/langchain-core/callbacks/base/BaseCallbackHandler ; https://docs.langchain.com/oss/python/langgraph/GRAPH_RECURSION_LIMIT ; https://reference.langchain.com/python/deepagents/graph/create_deep_agent . Используем заявленный API, не утверждаем фактическую совместимость до запуска SDK-тестов.
