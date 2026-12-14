# Empath 0.7.0 — актуальная архитектура (Iteration 06)

## Границы
Один Python-процесс приложения, два интерфейса: CLI и HTTP. Нет БД, аутентификации, истории между запросами, отдельного gateway или собственного агентного фреймворка. HTTP предназначен для локальной разработки, не для публичного доступа.

```mermaid
flowchart TD
  CLI[CLI main.py] --> F[Agent Factory]
  HTTP[FastAPI api.py] --> S[ChatRequest / ChatResponse]
  S --> F
  C[YAML + environment + Pydantic] --> F
  F --> M[Model Factory]
  F --> G[Native Deep Agents graph]
  M --> G
  P[Prompts] --> G
  T[calculate_sum] --> G
  K[Skills StateBackend] --> G
  G --> A[Subagent task]
  G --> O[OpenAI or compatible API]
  G --> R[JSON or SSE]
```

## Компоненты и контракты
- `main.py`: прежний синхронный CLI, не изменён.
- `config.py`: строгая конфигурация доверенного оператора, разрешение переменных окружения. Путь HTTP-конфигурации задаёт `EMPATH_CONFIG`, не клиент.
- `agent/factory.py`: сборка графа, нативные инструменты и субагенты, загрузка выбранных файлов навыков в состояние. Не изменён.
- `llm/factory.py`: выбор OpenAI или OpenAI-compatible; секреты из окружения. Не изменён.
- `schemas.py`: строгий JSON-контракт `prompt` (1–16000 символов, не пустой после strip); неизвестные поля отклоняются. `ChatResponse` содержит `request_id`, `text`.
- `api.py`: `create_app`, локальный health, асинхронный JSON-вызов, SSE-адаптер. Новый граф и payload на каждый запрос; синхронная подготовка через threadpool, инференс через `ainvoke` / `astream`. Общий mutable state приложения не используется.

## HTTP
| Метод | Путь | Результат |
|---|---|---|
| GET | /health | 200, liveness процесса, не readiness LLM |
| POST | /chat | 200, JSON с окончательным ответом |
| POST | /chat/stream | 200, text/event-stream |
| GET | /docs | OpenAPI UI |

Некорректный запрос: 422 с обезличенным сообщением. Ошибка подготовки или обычного вызова: 502. После начала SSE статус HTTP изменить нельзя: ошибка передаётся через `request.failed`. Идентификатор UUID генерируется сервером, это не ключ идемпотентности.

## SSE
```mermaid
sequenceDiagram
  participant C as Client
  participant H as FastAPI
  participant G as Deep Agents
  C->>H: POST /chat/stream
  H->>G: prepare fresh graph
  H-->>C: request.started
  H->>G: astream(messages, values, v2)
  loop graph execution
    G-->>H: StreamPart
    H-->>C: message.delta (root model text only)
  end
  G-->>H: final state
  H-->>C: message.completed (authoritative text)
  H-->>C: request.completed
```

Каждый кадр имеет `event: <name>`, `data: <JSON>` и пустую строку. JSON содержит request_id. `message.delta` несёт text; `message.completed` несёт весь окончательный text, который клиент **заменяет**, а не дописывает к накопленному тексту. `request.failed` содержит code=agent_error и завершает поток без success. Дельты могут включать промежуточный текст корневой модели перед вызовом tools; не гарантируется их совпадение с финальным ответом. Не транслируются структурированные reasoning-блоки, tool messages, аргументы вызовов или события дочернего namespace. Это фильтрация форматов, не полноценная DLP: модель всё ещё может вывести чувствительную информацию обычным текстом.

Выбран нативный `astream(..., stream_mode=["messages", "values"], subgraphs=True, version="v2")`. Root namespace пустой. Для дельт фильтр `langgraph_node == "model"` и тип AIMessageChunk. Финальный ответ определяется последним AI-сообщением без tool_calls. Реальная форма событий SDK ещё не проверена в данной среде. Документация: https://docs.langchain.com/oss/python/langgraph/streaming и https://reference.langchain.com/python/langgraph/pregel/main/Pregel/astream

## Отмена и ограничения
Генератор закрывает вложенный async iterator через aclosing, CancelledError не маскируется. Проверено явное закрытие генератора; полноценный сетевой disconnect и отмена удалённого инференса не подтверждены. Нет общей deadline, heartbeat, persistence, auth, concurrency limits, подтверждения операций записи, идемпотентности. Skills находятся в виртуальных файлах, но не защищены строгими ACL. Профиль локального сервера слушает 127.0.0.1.

## Дальнейшее развитие
Memory — следующая итерация: постоянное состояние и изоляция диалогов. Целевая архитектура остаётся в specifications; не считать её реализованной. Предыдущая архитектура сохранена в ARCHITECTURE_ITERATION_05.md.
