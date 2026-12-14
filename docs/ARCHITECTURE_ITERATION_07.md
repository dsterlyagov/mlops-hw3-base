# Empath 0.8.0 — актуальная архитектура (Iteration 07)

## Границы
Одно Python 3.13 приложение: CLI, FastAPI, Deep Agents, LangChain, PostgreSQL checkpointing (опционально). Нет отдельного Dialog Service, авторизации, RAG или долговременной семантической памяти. CLI остаётся stateless. HTTP предназначен исключительно для доверенного локального использования, один worker.

```mermaid
flowchart TD
    Client --> API[FastAPI /chat и /chat/stream]
    CLI --> Factory[Agent Factory]
    API --> Guard[Conversation guard]
    Guard --> Factory
    API --> Life[ASGI lifespan]
    Life --> Saver[AsyncPostgresSaver]
    Factory --> Graph[Deep Agents / LangGraph]
    Factory --> Config[YAML + Pydantic]
    Graph --> Model[Model Factory]
    Graph --> Tools[Tools / Skills / Subagents]
    Graph --> Saver
    Saver --> DB[(PostgreSQL 17)]
```

## Компоненты и контракты
- `config.py`: существующая валидация конфигурации модели и агента; не менялась.
- `agent/factory.py`: принимает опциональный `checkpointer`; передаёт нативному `create_deep_agent`. Граф строится на запрос. `build_input` передаёт только новую реплику и выбранные файлы Skills, не всю историю.
- `memory.py`: `open_checkpointer()` открывает асинхронный saver и вызывает `setup()` при запуске; закрывает его при завершении. Если DSN отсутствует, возвращает None. `graph_options()` переводит UUID в LangGraph thread_id. `conversation_guard()` резервирует активный ID в одном event loop и снимает резерв в finally.
- `api.py`: владеет lifespan, единым saver и набором активных диалогов. Выдаёт новый UUID при отсутствии идентификатора в режиме памяти, использует переданный UUID для продолжения. В stateless режиме ID равен null, явный ID отклоняется с 503. Передаёт config и в ainvoke, и в astream.
- `schemas.py`: UUID | None для conversation_id; сохраняет прежние поля.
- `compose.yml`: PostgreSQL 17, локальный порт 5433, именованный volume empath_db. `make db-down` не удаляет volume.

## Поток исполнения
```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant G as LangGraph
    participant P as PostgreSQL
    C->>A: prompt + optional conversation_id
    A->>A: Generate UUID or reuse, guard
    A->>G: New input + configurable.thread_id
    G->>P: Load checkpoint
    G->>G: Model / tools / skills
    G->>P: Write checkpoints
    G-->>A: Final state or stream events
    A-->>C: Response + conversation_id
    A->>A: Release guard
```

## HTTP contract
POST /chat and /chat/stream accept {"prompt":"...", "conversation_id":"UUID"}; ID optional. JSON response contains request_id, conversation_id, text. SSE request.started contains conversation_id; subsequent events retain request_id. Final message.completed remains authoritative. Invalid UUID: 422. Busy thread: 409 before streaming starts, or request.failed with conversation_busy if a race occurs after headers. Explicit ID without storage: 503. Other agent failures: 502 or request.failed.

## Persistence semantics and limitations
LangGraph checkpoint state is not a transactional history of only completed turns. Intermediate messages, tool calls, and files can be saved on failure/cancellation; there is no separate completed-turn ledger or recovery policy yet. The same UUID should only be reused with a compatible graph/configuration. No user/tenant ownership verification; possession of a UUID is not authentication. Guard is process-local, not safe across multiple workers/replicas. PostgreSQL access uses one saver connection; pooling and migration orchestration deferred. No automatic retention, deletion, encryption policy or context budget. Skills remain virtual files and may be changed in state; selected source files are seeded on each turn. No semantic memory or cross-thread retrieval. Database startup failures fail startup rather than silently disabling persistence. /health is liveness, not database readiness.

## To-be
Iteration 08 adds vector retrieval and later long-term semantic facts; security, request state ledger, distributed concurrency, budgets and telemetry remain subsequent work. Long-term requirements in specifications remain target, not implemented claims.

## References
- https://reference.langchain.com/python/langgraph.checkpoint.postgres/aio/AsyncPostgresSaver
- https://reference.langchain.com/python/langgraph.checkpoint.postgres
