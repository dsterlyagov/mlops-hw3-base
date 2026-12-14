> Текущая версия: 0.10.2 / Iteration 09c. Новый раздел в конце документа дополняет предыдущие итерации.

# Empath 0.10.1 — Iteration 09b: Request Lifecycle & Idempotency

## Текущее состояние
Одно приложение Python 3.13, CLI и FastAPI, Deep Agents, LangGraph, PostgreSQL + pgvector. К архитектуре 09 добавлен `journal.py`: постоянный журнал HTTP-запросов и атомарное резервирование ключа. Остальные границы, RAG, memory, Tools/Skills/Subagents и выбор LLM сохранены. [Снимок итерации 09](ARCHITECTURE_ITERATION_09.md).

```mermaid
flowchart TD
  C[Client] --> A[FastAPI / Bearer Auth]
  A --> J[Journal claim]
  J -->|new| G[Capacity / conversation guard / budget]
  J -->|completed| R[Replay final result]
  J -->|running or conflict| E[HTTP 409]
  G --> F[Agent Factory]
  F --> DA[Deep Agents / LangGraph]
  DA --> L[LLM provider]
  DA --> T[Tools / Skills / Subagents]
  DA --> P[Checkpoint]
  T --> Q[RAG / access filter]
  P --> DB[(PostgreSQL + pgvector)]
  Q --> DB
  J --> DB
  DA --> Z[Finalize journal]
  Z --> DB
  Z --> O[JSON or SSE completion]
  A --> S[GET request status]
  S --> J
  CLI[CLI] --> F
```

## Журнал и контракт
`empath_requests`: составной первичный ключ `(scope, idem_key)`; уникальный `request_id`, `payload_hash`, `status`, `result` JSONB, безопасный код ошибки, timestamps. Scope = хэш tenant/user/role (существующий `thread_key`), без зависимости от токена. В insecure local один общий namespace. Ключ клиента — HTTP `Idempotency-Key`, ASCII, 1–128 символов без пробелов; необязателен, иначе создаётся отдельный серверный ключ. SHA-256 вычисляется по валидированному ChatRequest (prompt + conversation_id), не по сгенерированному UUID. JSON и SSE намеренно используют один namespace ключей. Повтор возвращает фактический request_id, conversation_id и окончательный текст первоначального запроса. Изменение prompt/UUID при том же ключе — 409. Изменение роли создаёт отдельный namespace. Конфигурация модели при replay не пересчитывается.

| Состояние | Переход | Повтор того же ключа |
|---|---|---|
| running | атомарный INSERT до исполнения | 409, не запускает граф |
| completed | сохранение полного ответа до выдачи финального результата | тот же JSON или SSE без новой генерации |
| failed | код ошибки, без result | 409, не исполняется |
| cancelled | закрытие потока/отмена, без result | 409, не исполняется |

```mermaid
sequenceDiagram
  participant C as Client
  participant A as API
  participant J as Journal / PostgreSQL
  participant G as Agent graph
  C->>A: POST /chat + Idempotency-Key
  A->>J: INSERT ON CONFLICT DO NOTHING
  J-->>A: new running row
  A->>G: invoke once
  G-->>A: final response
  A->>J: UPDATE completed + result
  J-->>A: commit
  A-->>C: response (may be lost)
  C->>A: repeat same key + body
  A->>J: lookup existing row
  J-->>A: completed response
  A-->>C: same response, no agent call
```

GET `/requests/{request_id}` uses authenticated scope and returns request_id, status, result, error; foreign/unknown request returns 404. No prompt, token, hash, or raw exception exposed. Journal stores final answer in cleartext in DB, so access, backup and retention policies are required for real personal data. Without DSN the journal uses process-local memory: no durability, no retention cleanup. One worker only, as before.

## SSE and cancellation
The live stream is unchanged for intermediate root-model deltas. Before emitting `message.completed` the final result is committed to journal. Replayed streams emit started, completed message, request completed, without simulated deltas. A partial failed/cancelled stream is never replayed as completed; same key is rejected. Journal writes on cancellation are shielded from normal AnyIO cancellation. Hard process termination, DB outage and disconnect before stream iteration can leave running records; automatic stale recovery intentionally absent (ambiguous side effects). Checkpoints and journal commits are independent; no atomic transaction across graph state and journal, no rollback of partial checkpoints.

## Controlled retries
`EMPATH_LIMITS.max_readonly_attempts` defaults to 1, range 1–3. Opt-in for JSON requests without checkpoint only, with allowlisted read-only configured tools (`calculate_sum`, `search_knowledge`) in all agents. Same request-local Budget and absolute deadline across attempts. Retry 429/5xx/APITimeoutError, exponential backoff 0.25 s, 0.5 s. No retries after partial streaming output; no whole-graph retry with persistent state. SDK retries remain disabled. Configuration used to check the allowlist is reused for the retry. Callback propagation/actual remote cancellation remain unverified. DB connection/statement timeout 5s each; journal operations are not strictly within the graph deadline.

## Remaining homework gaps
Durable conversation ownership registry and complete message ledger, long-term fact memory, safe write confirmation and external ticket idempotency, distributed locking, stale-running recovery, total token/cost budgets, full fault injection, observability, deployment/experiments. No new subject-specific write tools. This is a teaching stand, not production-ready.

## Architecture inherited from Iteration 09
The following snapshot describes unchanged components; its statements about pending journal/retries are superseded by the sections above.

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

## Iteration 09c — Long-term Memory (0.10.2)

Этот раздел актуализирует предыдущую архитектуру 09b. Все ранее описанные ограничения сохраняются, если ниже не указано обратное. Долговременная память опциональна и включается отдельным профилем `configs/memory.yml`. `RagConfig` повторно используется как схема настроек эмбеддингов, но RAG и память имеют отдельные настройки и таблицы.

```mermaid
flowchart TD
  C[HTTP client] --> A[Bearer authentication]
  A --> M[Memory CRUD / search / rebuild]
  A --> Q[Chat / SSE / Request journal]
  Q --> P[prepare: retrieve current facts]
  M --> E[Embedding model]
  P --> E
  E --> V[(PostgreSQL memory_facts + pgvector)]
  P --> F[Agent Factory: per-request system prompt]
  F --> D[Deep Agents]
  D --> K[(LangGraph checkpoints)]
  D --> R[(Knowledge index)]
```

### Контракты и ответственность

- `longterm.py`: модели входных данных, CRUD, семантический поиск, восстановление векторов. Не импортирует Deep Agents. Использует `rag.connect`, `embedding`, `fingerprint`, `vector`.
- `api.py`: Bearer identity обязательна для всех операций памяти, даже в insecure-local. Проверяет включение профиля и наличие DSN; ошибки БД/провайдера нормализуются в 503. Невалидный вход — 422; несовпадение версии, чужой или отсутствующий факт — одинаковый 409.
- `agent/factory.py`: добавляет найденные факты в системный промпт конкретного экземпляра графа. Факты считаются недоверенными данными; приоритет имеют актуальные API и документация. CLI остаётся без долговременной памяти, не получает identity.
- `config.py`: `memory: RagConfig | None`, по умолчанию отключено. Векторный поиск exact cosine, Top-K=4, бюджет JSON-контекста 3000 символов в поставляемом профиле. Запрос для извлечения ограничен первыми 4000 символами.

### Модель хранения и согласованность

`memory_facts`: UUID, tenant_id, user_id, content, version, is_deleted, embedding, fingerprint, updated_at. Владелец — пара tenant/user, без разделения личных предпочтений по роли; роль не даёт доступа к чужим фактам. В PostgreSQL один источник истины: текст и его вектор находятся в одной записи и обновляются атомарно. При ошибке эмбеддинга изменение текста не коммитится. Обновление и удаление требуют ожидаемую версию; успешная операция увеличивает её. Удаление сохраняет tombstone и очищает текст и вектор. Поиск выбирает только текущие не удалённые записи владельца с подходящим fingerprint модели. Векторы другой модели не участвуют в выдаче до перестроения. Запрос SQL параметризован. Для малой нагрузки используется точный поиск без внешнего индекса.

Восстановление: выбирает живые факты владельца, повторно вычисляет векторы из текста и обновляет только запись с совпадающей версией и `NOT is_deleted`. Удалённые факты не восстанавливаются. В текущем варианте advisory lock вокруг DDL и транзакции сериализует операции памяти; это простой учебный вариант, не рассчитанный на крупный корпус. Rebuild выполняется синхронно для текущего владельца. Отдельного асинхронного процесса индексации нет.

```mermaid
sequenceDiagram
  participant U as Client
  participant A as API
  participant M as Memory
  participant P as PostgreSQL
  participant G as Agent
  U->>A: POST /memory/facts + Bearer
  A->>M: save(trusted identity, content)
  M->>P: insert text + vector, version 1
  A-->>U: UUID + version
  U->>A: POST /chat (new conversation)
  A->>M: semantic search for same owner
  M->>P: filter owner/live/fingerprint before Top-K
  P-->>M: current facts
  A->>G: per-request prompt with facts
  G-->>U: response (via API)
```

### Границы гарантий

- Поиск после коммита изменения не возвращает старую версию; после коммита удаления — удалённую запись. Уже выполняющийся запрос мог получить старый снимок до коммита. Нет механизма отзыва контекста в полёте.
- Старые реплики, checkpoints, кэшированные ответы журнала и резервные копии не переписываются. Факт, ранее процитированный в диалоге, может остаться в его истории или резюме. Поэтому строгое требование об исключении любого упоминания удалённого факта из будущего контекста старого диалога ещё не закрыто. Новый диалог получает актуальный retrieval. Не заявляется полное удаление персональных данных.
- Запись фактов исключительно явными HTTP-командами. Не реализованы LLM tools для распознавания команды «запомни» и подтверждения; автоизвлечение не требуется заданием. CRUD не использует request journal, POST может создать дубликат при повторе, PUT/DELETE защищены optimistic version. Операции памяти не подчинены общему бюджету чат-запроса; у БД и embedding API собственные таймауты. Нужны лимиты количества фактов/перестроений и защита от перегрузки.
- Текст фактов передаётся настроенному embedding-провайдеру, а релевантные факты — LLM. Для чувствительных данных используйте разрешённый локальный провайдер и соответствующие политики; демонстрационный профиль облачный. Промпт не является полной защитой от injection.
- Проверены unit/HTTP-тесты с mock; реальный pgvector, SDK, восстановление после перезапуска и качество retrieval требуют интеграционного запуска.
