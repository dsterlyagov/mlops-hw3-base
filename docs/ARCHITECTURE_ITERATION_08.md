# Empath 0.9.0 — актуальная архитектура (Iteration 08)

## Границы
Одно Python 3.13 приложение, CLI и FastAPI. Deep Agents управляет Tools, Skills и Subagents, LangGraph — графом и опциональными PostgreSQL checkpoints. RAG добавлен как один модуль `rag.py`, без отдельного сервиса или ORM. Предыдущая архитектура: [Iteration 07](ARCHITECTURE_ITERATION_07.md). Долгосрочная архитектура находится в specifications/ и не описывает готовую функциональность.

```mermaid
flowchart TD
    CLI --> Factory[Agent Factory]
    API[FastAPI / SSE] --> Factory
    Factory --> DA[Deep Agents]
    DA --> Models[Model Factory: cloud / compatible]
    DA --> CP[Optional AsyncPostgresSaver]
    DA --> Tools[Tools / Skills / Subagents]
    Tools --> Search[search_knowledge]
    Search --> Emb[Embedding API]
    Search --> PG[(PostgreSQL + pgvector)]
    CP --> PG
    Seed[Seed CLI + JSONL] --> Emb
    Seed --> PG
```

## Компоненты
| Компонент | Ответственность |
|---|---|
| config.py | Валидация YAML, .env, опциональная конфигурация RAG |
| agent/factory.py | Сборка нативного графа, привязка search_knowledge к конфигурации сервера |
| llm/factory.py | Выбор chat model, не зависит от embedding model |
| rag.py | Проверка корпуса, чанки, embedding client, атомарная индексация, поиск, tool closure |
| memory.py | Checkpointer, блокировка диалога в одном процессе |
| api.py / schemas.py | HTTP, SSE, conversation_id; API-контракты не менялись |
| prompts/rag.md | Инструкции цитирования и отказа при недостатке оснований |
| configs/rag.yml | Отдельный opt-in профиль, обычные профили сохранены |
| data/knowledge.jsonl | Неизменённый корпус ДЗ, включая устаревшие и закрытые документы |

## Индексация
27 записей исходного корпуса, 22 текущих последних версии, из них 19 публичных. Только публичные текущие документы отправляются embedding-провайдеру. Чанки по 800 символов с overlap 100, исходные смещения start_offset/end_offset. Идентификатор — document_id/version/chunk_id. Индекс содержит только активный снимок, оригинал остаётся в JSONL. SHA-256 корпуса, модели, endpoint, размерности и алгоритма задаёт revision. Повторный seed того же снимка не вызывает embedding API. Смена снимка атомарна: advisory lock сериализует seed, DELETE + INSERT + metadata выполняются в одной транзакции. Сбой откатывает изменения. Это полный rebuild, не инкрементальная индексация. Изменение данных требует нового seed. Переход на новую модель также требует seed; идентификатор модели не гарантирует неизменность весов внешнего провайдера.

## Retrieval
```mermaid
sequenceDiagram
    participant A as Agent
    participant T as search_knowledge
    participant E as Embedding API
    participant P as pgvector
    A->>T: query
    T->>E: embed_query
    T->>P: repeatable read / validate fingerprint
    T->>P: public only / cosine top-k
    P-->>T: chunks, score, revision
    T-->>A: bounded sources + IDs
    A-->>A: generate cited answer or abstain
```
SQL фильтрует public и tenant_id IS NULL до возврата текста. Tenant/operator документы пока недоступны даже при явном запросе модели. Поиск точный cosine без ANN; для малого корпуса достаточно. top_k и лимит сериализованного списка sources в символах настраиваются; это не общий токенный бюджет и не лимит всех вызовов. Сортировка стабильна при равных score. Метаданные индекса читаются в одной repeatable-read транзакции с поиском. Ошибка возвращается инструментом без DSN/ключей. В итоговом ответе ссылки на document_id/version требуются промптом, но не проверяются сервером.

## Ограничения и дальнейшие работы
Нет доверенной идентичности и tenant/RBAC retrieval, нет долгосрочных фактов, трассировки, общего токенного бюджета, проверки groundedness/citations и строгой защиты от prompt injection. Промпт — не security boundary. PostgreSQL и SDK интеграции ещё не проверены. Изменение image на pgvector/pgvector:pg17 сохраняет major version 17; перед заменой существующего контейнера сделайте резервную копию. Не удаляйте volume. Индексация требует прав CREATE EXTENSION. Профиль локального embedding endpoint может задавать base_url и собственные credentials; размерность проверяется по результату. Используется OpenAI-compatible embeddings API, а не произвольный протокол. Для production нужны управление схемой, права БД, pool и авторизация; текущий стенд локальный.
