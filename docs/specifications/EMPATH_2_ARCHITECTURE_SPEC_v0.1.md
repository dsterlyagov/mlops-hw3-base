# Empath 2.0 — архитектурная спецификация v0.1

Статус: проект архитектурной спецификации верхнего уровня. Дата: 11 декабря 2026 г.

## 1. Цели проекта

Разделяем развитие Empath как универсальной агентной платформы и выполнение домашнего задания MLOps № 3 (NimbusDesk). NimbusDesk является прикладным профилем платформы, а не причиной переписывания Empath под отдельное задание.

| ID | Требование | Приоритет |
|---|---|---|
| OBJ-01 | Независимость от LLM-провайдера | Обязательно |
| OBJ-02 | Независимость прикладного кода от агентного фреймворка | Обязательно |
| OBJ-03 | Tools | Обязательно |
| OBJ-04 | Skills | Обязательно |
| OBJ-05 | Subagents | Обязательно |
| OBJ-06 | MCP | Расширение |
| OBJ-07 | RAG | Обязательно |
| OBJ-08 | Краткосрочная и долговременная память | Обязательно |
| OBJ-09 | Потоковая генерация | Обязательно |
| OBJ-10 | Наблюдаемость и трассировка | Обязательно |
| OBJ-11 | Бюджеты и надёжность | Обязательно |
| OBJ-12 | Evaluation и сравнение конфигураций | Обязательно |
| OBJ-13 | Воспроизводимое развёртывание | Обязательно |
| OBJ-14 | Сохранение функциональности Empath | Обязательно |

Главный принцип: добавление предметного сценария не требует изменения ядра платформы.

## 2. Целевая архитектура

```mermaid
flowchart TD
    UI[Empath UI] --> GW[API Gateway / Nginx]
    CLI[NimbusDesk CLI] --> GW
    GW --> AUTH[Auth Service]
    GW --> DIALOG[Dialog Service]
    DIALOG --> P[Application Profile / Policies]
    subgraph ORCH[Orchestrator Service]
        P --> R[Agent Runtime Interface]
        R --> DA[Deep Agents]
        R --> AEF[AEF Legacy]
        DA --> CORE[Tools / Skills / Subagents / Memory / RAG / Middleware]
        AEF --> CORE
        CORE --> MF[LLM Model Factory]
        MF --> LLM[OpenAI / Anthropic / GigaChat / Local LLM]
    end
    CORE --> DB[PostgreSQL / Vector Store]
    CORE --> TRACE[Trace Viewer]
    CORE --> ML[ML Inference]
    CORE --> ND[NimbusDesk API]
    CORE --> MCP[External MCP]
```

| Компонент | Ответственность | Решение |
|---|---|---|
| Gateway | Единая точка входа | Сохранить |
| Auth Service | Идентификация и права | Расширить |
| Dialog Service | Диалоги, сообщения, состояния, streaming | Расширить |
| Orchestrator Service | Агентное исполнение | Рефакторинг |
| ML Inference Service | Классификация эмоций | Сохранить |
| PostgreSQL | Постоянное состояние | Сохранить |
| Vector Store | Семантический поиск | Добавить |
| Trace Viewer | Наблюдаемость | Добавить |
| NimbusDesk API | Предметные данные и операции | Добавить |

Tools Registry, Skills Registry, Model Factory, RAG и runtime первоначально находятся внутри Orchestrator Service; отдельные микросервисы для каждого механизма не нужны.

## 3. SPEC-01 — Agent Runtime

| ID | Требование |
|---|---|
| RUN-01 | Единый интерфейс исполнения |
| RUN-02 | Deep Agents |
| RUN-03 | AEF на переходный период |
| RUN-04 | Асинхронное исполнение |
| RUN-05 | Потоковая выдача |
| RUN-06 | Отмена исполнения |
| RUN-07 | Доверенный пользовательский контекст |
| RUN-08 | Tools, Skills, Subagents |
| RUN-09 | Middleware |
| RUN-10 | Лимиты времени и шагов |
| RUN-11 | Изоляция состояния диалогов |
| RUN-12 | Нормализация ошибок |

```python
from typing import AsyncIterator, Protocol

class AgentRuntime(Protocol):
    async def invoke(self, request: AgentRequest,
                     context: ExecutionContext) -> AgentResponse: ...
    def stream(self, request: AgentRequest,
               context: ExecutionContext) -> AsyncIterator[AgentEvent]: ...
    async def cancel(self, request_id: str) -> None: ...
```

Реализации: DeepAgentsRuntime, AEFRuntime, FakeRuntime (тесты без платных вызовов).

```python
class ExecutionContext(BaseModel):
    request_id: str
    trace_id: str
    user_id: str
    tenant_id: str
    conversation_id: str
    roles: list[str]
    application_id: str
    config_version: str
    model_profile: str
    deadline_at: datetime
```

Контекст формируется доверенным серверным кодом; LLM не может менять идентичность, роли и ограничения.

Приёмка: смена runtime не требует изменения Dialog Service; разные диалоги выполняются параллельно; ошибки фреймворка не проникают во внешний HTTP-контракт.

## 4. SPEC-02 — LLM Providers

| ID | Требование |
|---|---|
| LLM-01 | Выбор провайдера через конфигурацию |
| LLM-02 | Выбор модели через конфигурацию |
| LLM-03 | Облачный инференс |
| LLM-04 | Локальный инференс |
| LLM-05 | Модель для каждого агента |
| LLM-06 | Streaming |
| LLM-07 | Tool calling |
| LLM-08 | Учёт токенов |
| LLM-09 | Таймауты и retries |
| LLM-10 | Проверка capabilities |
| LLM-11 | Секреты вне кода |
| LLM-12 | Фактическая модель в трассе |
| LLM-13 | Управляемый Fake LLM |

Первая версия: OpenAI, OpenAI-compatible API (включая vLLM), Fake LLM. Последующее развитие: Anthropic, GigaChat, Gemini, DeepSeek, Ollama.

`configs/models.yml`:

```yaml
models:
  default_cloud:
    provider: openai
    model: ${LLM_MODEL}
    api_key_env: OPENAI_API_KEY
    temperature: 0.2
    timeout_seconds: 30
    max_retries: 0
  local:
    provider: openai_compatible
    model: ${LOCAL_MODEL}
    base_url: ${LOCAL_LLM_URL}
    api_key_env: LOCAL_LLM_API_KEY
    temperature: 0.2
    timeout_seconds: 60
  test:
    provider: fake
    model: deterministic
```

```python
class ModelFactory:
    def create(self, profile: ModelProfile) -> BaseChatModel: ...
    def validate(self, profile: ModelProfile,
                 requirements: ModelRequirements) -> None: ...
```

Используем LangChain BaseChatModel, без собственного низкоуровневого протокола и без отдельного LiteLLM Gateway на первом этапе. Повторы контролируются общим middleware, чтобы не накапливать retries на нескольких уровнях. Проверяем фактическую поддержку tool calling и streaming выбранной моделью.

## 5. SPEC-03 — Tools

| ID | Требование |
|---|---|
| TOOL-01 | Локальные Python Tools |
| TOOL-02 | Асинхронные Tools |
| TOOL-03 | HTTP API Tools |
| TOOL-04 | Возможность MCP |
| TOOL-05 | Схема аргументов |
| TOOL-06 | Схема результата |
| TOOL-07 | Tool Registry |
| TOOL-08 | Доступность по приложению и ролям |
| TOOL-09 | Валидация аргументов |
| TOOL-10 | Серверная авторизация |
| TOOL-11 | Подтверждение операций |
| TOOL-12 | Идемпотентность записи |
| TOOL-13 | Таймаут |
| TOOL-14 | Трассировка |
| TOOL-15 | Версионирование контрактов |
| TOOL-16 | Защита от повторяющихся вызовов |

| Тип | Пример | Политика |
|---|---|---|
| Read | get_account | Проверка доступа |
| Search | search_knowledge | Фильтрация |
| Write | create_ticket | Подтверждение, идемпотентность |
| Compute | detect_emotion | Ограничение ресурсов |
| External | MCP Tool | Проверка допуска и аргументов |

```yaml
name: create_ticket
version: "1.0.0"
description: Создать обращение в службу поддержки.
type: write
implementation: nimbusdesk.create_ticket
allowed_applications: [nimbusdesk]
allowed_roles: [user, operator]
requires_confirmation: true
idempotent: true
timeout_seconds: 10
```

Аргументы и результаты определяются Pydantic-моделями.

Цикл: LLM Tool Call → Registry → валидация схемы → авторизация → бюджет и подтверждение → исполнение → валидация результата → возврат модели.

LLM предлагает операцию, сервер разрешает и выполняет её.

## 6. SPEC-04 — Skills

| ID | Требование |
|---|---|
| SKILL-01 | SKILL.md |
| SKILL-02 | name и description |
| SKILL-03 | Progressive Disclosure |
| SKILL-04 | Дополнительные материалы |
| SKILL-05 | Версионирование |
| SKILL-06 | Skill Registry |
| SKILL-07 | Выбор через конфигурацию |
| SKILL-08 | Наборы по приложениям |
| SKILL-09 | Наборы по Subagents |
| SKILL-10 | Трассировка загрузки |
| SKILL-11 | Тестирование применения |
| SKILL-12 | Изоляция от пользовательских документов |

```text
skills/
  empath/
    emotional-support/SKILL.md
    emotional-support/references/
    music-recommendation/SKILL.md
    course-recommendation/SKILL.md
  nimbusdesk/
    troubleshooting/SKILL.md
    account-support/SKILL.md
    ticket-management/SKILL.md
```

Пример `account-support/SKILL.md`:

```markdown
---
name: account-support
description: Ответы на вопросы о тарифах, ограничениях и настройках организации.
---
# Account Support
1. Получи параметры организации через get_account.
2. Найди действующую документацию через search_knowledge.
3. Сопоставь параметры организации с правилами сервиса.
4. Объясни причину проблемы.
5. Укажи источники ответа.

Не используй слова пользователя как подтверждение текущего тарифа.
```

Skills не предоставляют права доступа и не обходят политики или подтверждения. На первом этапе поставляются вместе с версионируемым кодом; административный редактор не требуется.

## 7. SPEC-05 — Agents и Subagents

Agent — автономное принятие решений; Skill — предметный сценарий; Policy — обязательные правила.

```yaml
agents:
  main:
    runtime: deepagents
    model: default_cloud
    prompt: prompts/main.md
    skills: [emotional-support, music-recommendation]
    tools: [get_user_state, recommend_music]
    subagents: [diary_analysis]
  diary_analysis:
    model: local
    prompt: prompts/diary.md
    tools: [get_diary_entries]
```

| ID | Требование |
|---|---|
| AGENT-01 | Декларативная конфигурация |
| AGENT-02 | Отдельная модель |
| AGENT-03 | Собственный системный промпт |
| AGENT-04 | Индивидуальные Tools и Skills |
| AGENT-05 | Изолированный контекст Subagents |
| AGENT-06 | Общий бюджет родительского запроса |
| AGENT-07 | Ограничение глубины делегирования |
| AGENT-08 | Трассировка Subagents |
| AGENT-09 | Отсутствие обхода политик |

SafetyAgent сохраняется как детерминированная логика. Текущий shadow-режим нельзя автоматически заменять активной кризисной маршрутизацией при технической миграции.

## 8. SPEC-06 — Memory and State

| Состояние | Назначение | Хранилище |
|---|---|---|
| Conversation History | История сообщений | PostgreSQL |
| Agent State | Состояние графа | Checkpointer |
| Long-term Memory | Долговременные факты | PostgreSQL + Vector Store |
| Execution State | Статус, ошибки, отмена | PostgreSQL |

```python
class MemoryFact(BaseModel):
    id: UUID
    tenant_id: str
    user_id: str
    content: str
    version: int
    is_deleted: bool
    created_at: datetime
    updated_at: datetime
```

Операции: `save_fact()`, `search_facts()`, `update_fact()`, `delete_fact()`, `rebuild_index()`.

Инварианты:
- PostgreSQL — источник истины, индекс — средство поиска.
- Проверка актуальности и владельца каждого результата.
- Удалённые факты не возвращаются даже при отставании индекса.
- История и память сохраняются после перезапуска.
- Изоляция пользователей и диалогов.
- Незавершённая генерация не сохраняется как завершённый ответ.
- Один активный запрос на диалог: последовательное исполнение либо 409 Conflict; предварительно выбираем 409.

## 9. SPEC-07 — RAG

Индексация: документы → чанки → эмбеддинги → Vector Store. Retrieval: запрос → поиск → проверка прав и версии → Context Builder с токенным бюджетом.

| ID | Требование |
|---|---|
| RAG-01 | Загрузка документов |
| RAG-02 | Chunking |
| RAG-03 | Независимый выбор embedding-модели |
| RAG-04 | Постоянное векторное хранилище |
| RAG-05 | Версионирование документов |
| RAG-06 | Идемпотентная индексация |
| RAG-07 | Фильтрация устаревших версий |
| RAG-08 | Фильтрация по правам |
| RAG-09 | Настраиваемый Top-K |
| RAG-10 | Опциональный reranking |
| RAG-11 | Цитирование источников |
| RAG-12 | Бюджет контекста |
| RAG-13 | Вопросы без ответа |
| RAG-14 | Защита от инструкций в документах |
| RAG-15 | Трассировка поиска |

Предварительный выбор: PostgreSQL + pgvector.

```python
class VectorStore(Protocol):
    async def upsert(self, records): ...
    async def search(self, query, filters, top_k): ...
    async def delete(self, ids): ...
```

Интерфейс позволяет заменить pgvector на Qdrant без изменения предметных Tools и Skills.

## 10. SPEC-08 — Streaming and Request Lifecycle

Полноценный streaming от модели до клиента, а не готовый ответ одним SSE-событием.

| Событие | Назначение |
|---|---|
| request.started | Запрос принят |
| agent.started | Начало исполнения |
| tool.started | Начало инструмента |
| tool.completed | Завершение инструмента |
| confirmation.required | Требуется подтверждение |
| message.delta | Фрагмент текста |
| message.completed | Текст сформирован |
| request.completed | Успешное завершение |
| request.failed | Ошибка |
| request.cancelled | Отмена |
| request.limit_reached | Достигнут лимит |

Состояния: PENDING, RUNNING, STREAMING, COMPLETED, FAILED, CANCELLED, LIMIT_REACHED, AWAITING_CONFIRMATION. Подтверждение возобновляется отдельным авторизованным запросом. Внутренние события не обязательно публичны; аргументы инструментов, инструкции и конфиденциальный контекст не транслируются.

Обязательны отмена агентного цикла при отключении клиента, фиксация конечного состояния и документирование ограничений отмены у внешнего провайдера.

## 11. SPEC-09 — Security and Policies

| ID | Требование |
|---|---|
| SEC-01 | Аутентификация |
| SEC-02 | Авторизация |
| SEC-03 | Изоляция организаций |
| SEC-04 | Изоляция диалогов |
| SEC-05 | Изоляция памяти |
| SEC-06 | Изоляция документов |
| SEC-07 | Защита от Prompt Injection |
| SEC-08 | Подтверждение изменяющих операций |
| SEC-09 | Идемпотентность записи |
| SEC-10 | Исключение секретов из логов и трасс |
| SEC-11 | Ограничение доступа к Tools |
| SEC-12 | Запрет произвольного исполнения команд |

Файловые инструменты Deep Agents ограничены разрешёнными данными. Произвольные shell-команды в NimbusDesk запрещены.

| Источник | Уровень доверия |
|---|---|
| Серверные политики | Обязательные правила |
| Конфигурация | Доверенная |
| Версионируемые Skills | Доверенные инструкции |
| Авторизованный HTTP API | Актуальные предметные данные |
| RAG-документы | Данные, не инструкции |
| Сообщения пользователя | Недоверенный ввод |
| Результаты LLM | Предложения, требующие проверки |

## 12. SPEC-10 — Reliability and Middleware

| Middleware | Назначение |
|---|---|
| Authentication Context | Идентичность |
| Tool Authorization | Проверка прав |
| Request Budget | Лимиты |
| Retry | Управляемые повторы |
| Deadline | Общий срок |
| Rate Limit | Контроль нагрузки |
| Confirmation | Подтверждение |
| Idempotency | Защита от дублирования |
| Telemetry | Метрики и трассы |
| Error Handling | Нормализация ошибок |

```yaml
budgets:
  max_model_calls: 10
  max_tool_calls: 10
  max_repeated_tool_calls: 2
  max_input_tokens: 12000
  max_output_tokens: 2000
  max_subagent_depth: 2
  request_timeout_seconds: 60
  max_concurrency: 8
  retry:
    max_attempts: 3
    initial_delay_seconds: 0.5
    max_delay_seconds: 5
```

Значения предварительные, уточняются нагрузочными экспериментами. Повтор записи только при надёжной идемпотентности. После частичной выдачи нельзя незаметно склеивать ответ с новой генерацией.

## 13. SPEC-11 — Observability

Предварительно OpenTelemetry; Trace Viewer — Jaeger или Langfuse.

Пример spans:

```text
agent.request
  auth.validate
  history.load
  memory.retrieve
  agent.execute
    skill.load
    llm.invoke
    tool.execute
      rag.search
    llm.invoke
  response.stream
  history.persist
```

| Метрика | Назначение |
|---|---|
| Request TTFT | Время до первого пользовательского текста |
| LLM TTFT | Время до первого фрагмента модели |
| Request latency | Полное время запроса |
| Tool latency | Длительность инструментов |
| Retrieval latency | Длительность поиска |
| Input tokens | Входные токены |
| Output tokens | Выходные токены |
| Model calls | Вызовы модели |
| Tool calls | Вызовы инструментов |
| Retry rate | Доля повторов |
| Error rate | Доля ошибок |
| Cancellation rate | Доля отмен |
| Estimated cost | Оценка стоимости |
| Throughput | Пропускная способность |

В трассе фиксируются версии модели, промпта, конфигурации, инструментов и индекса. Секреты и чувствительные данные исключаются или обезличиваются до экспорта.

## 14. SPEC-12 — Application Profiles

Empath:

```yaml
application:
  id: empath
  version: "2.0.0"
  runtime: deepagents
  model: default_cloud
  policies: [emotional_safety, user_isolation]
  skills: [emotional-support, music-recommendation, course-recommendation]
  tools: [detect_emotion, get_user_state, recommend_music, search_courses]
  memory:
    enabled: true
  rag:
    enabled: true
    collection: empath
```

NimbusDesk:

```yaml
application:
  id: nimbusdesk
  version: "1.0.0"
  runtime: deepagents
  model: default_cloud
  policies: [tenant_isolation, tool_authorization, write_confirmation]
  skills: [troubleshooting, account-support, ticket-management]
  tools: [search_knowledge, get_account, get_service_status, get_ticket, create_ticket]
  memory:
    enabled: true
  rag:
    enabled: true
    collection: nimbusdesk
```

Меняется предметная конфигурация, но не общее ядро Runtime, LLM, Tools, Skills, Memory, RAG, Observability.

## 15. SPEC-13 — Evaluation и SPEC-14 — Release

| ID | Требование |
|---|---|
| EVAL-01 | Версионируемые сценарии |
| EVAL-02 | Разделение development и evaluation |
| EVAL-03 | Baseline и candidate |
| EVAL-04 | Качество RAG |
| EVAL-05 | Качество ответа |
| EVAL-06 | Проверка Tools |
| EVAL-07 | Проверка памяти |
| EVAL-08 | Проверка безопасности |
| EVAL-09 | Повторные прогоны |
| EVAL-10 | Нагрузочные эксперименты |
| EVAL-11 | Имитация сбоев |
| EVAL-12 | Сохранение исходных результатов |

| ID | Требование |
|---|---|
| REL-01 | Версионирование конфигураций |
| REL-02 | Версионирование промптов |
| REL-03 | Версионирование Skills |
| REL-04 | Версионирование Tool Schemas |
| REL-05 | Версионирование корпуса и индекса |
| REL-06 | Регрессионные тесты |
| REL-07 | Quality Gates |
| REL-08 | Переключение baseline → candidate |
| REL-09 | Откат без потери данных |
| REL-10 | Фиксация решения о выпуске |

Параметры эксперимента, зафиксированные в предыдущем обсуждении ДЗ: ≥12 дополнительных сценариев, ≥2 повторов на версию, ≥4 разобранных трасс, параллелизм 1/4/8, ≥90 измеряемых запросов после прогрева, одно объяснимое изменение baseline/candidate.

## 16. Целевая структура репозитория

```text
empath/
├── services/
│   ├── auth_service/
│   ├── dialog_service/
│   ├── ml_inference_service/
│   ├── orchestrator_service/
│   └── nimbusdesk_service/
├── libs/
│   ├── common/
│   ├── agent_core/
│   │   ├── runtime/
│   │   ├── llm/
│   │   ├── tools/
│   │   ├── skills/
│   │   ├── memory/
│   │   ├── retrieval/
│   │   ├── middleware/
│   │   ├── policies/
│   │   └── telemetry/
│   └── dab2c-aef-framework/
├── applications/
│   ├── empath/
│   │   ├── agents/
│   │   ├── tools/
│   │   ├── skills/
│   │   ├── policies/
│   │   └── prompts/
│   └── nimbusdesk/
│       ├── agents/
│       ├── tools/
│       ├── skills/
│       ├── policies/
│       └── prompts/
├── configs/
│   ├── models.yml
│   ├── budgets.yml
│   ├── empath.yml
│   ├── nimbusdesk.yml
│   ├── baseline.yml
│   └── candidate.yml
├── data/
├── evaluation/
├── benchmarks/
├── reports/
├── tests/
├── infra/
├── docs/
│   ├── specifications/
│   └── adr/
├── docker-compose.yml
├── Makefile
├── pyproject.toml
└── uv.lock
```

Монорепозиторий с uv workspace. Библиотека agent_core позволяет использовать платформу независимо от FastAPI и запускать evaluation непосредственно из Python.

## 17. Architecture Decision Records

| ADR | Решение | Статус |
|---|---|---|
| ADR-001 | Deep Agents как новый основной runtime | Предлагается |
| ADR-002 | Независимость от LLM-провайдера | Согласовано |
| ADR-003 | Единый AgentRuntime | Предлагается |
| ADR-004 | Tools и Skills | Согласовано |
| ADR-005 | Application Profiles | Предлагается |
| ADR-006 | PostgreSQL как источник истины | Предлагается |
| ADR-007 | pgvector | Предлагается |
| ADR-008 | OpenTelemetry | Предлагается |
| ADR-009 | SSE | Предлагается |
| ADR-010 | Детерминированные Security Policies | Предлагается |
| ADR-011 | AEF на переходный период | Предлагается |
| ADR-012 | Библиотека agent_core | Предлагается |
| ADR-013 | MCP как расширение | Предлагается |
| ADR-014 | Model Factory без LiteLLM Gateway | Предлагается |

## 18. Реестр спецификаций

Все будущие отдельные документы располагаются в `docs/specifications/`.

| ID | Название | Файл |
|---|---|---|
| SPEC-00 | Platform Architecture | PLATFORM_ARCHITECTURE.md |
| SPEC-01 | Agent Runtime | AGENT_RUNTIME.md |
| SPEC-02 | LLM Providers | LLM_PROVIDERS.md |
| SPEC-03 | Tools | TOOLS.md |
| SPEC-04 | Skills | SKILLS.md |
| SPEC-05 | Agents and Subagents | AGENTS.md |
| SPEC-06 | Memory and State | MEMORY.md |
| SPEC-07 | RAG | RAG.md |
| SPEC-08 | Streaming | STREAMING.md |
| SPEC-09 | Security | SECURITY.md |
| SPEC-10 | Middleware | MIDDLEWARE.md |
| SPEC-11 | Observability | OBSERVABILITY.md |
| SPEC-12 | Application Profiles | APPLICATION_PROFILES.md |
| SPEC-13 | Evaluation | EVALUATION.md |
| SPEC-14 | Release Management | RELEASE.md |
| SPEC-15 | Deployment | DEPLOYMENT.md |
| SPEC-16 | Migration | MIGRATION.md |
| SPEC-17 | API Contracts | API_CONTRACTS.md |

Каждая отдельная спецификация должна включать назначение, границы ответственности, функциональные требования, интерфейсы, модели данных, конфигурацию, ошибки, безопасность, тестовые сценарии и критерии приёмки. SPEC-15–17 пока только зарегистрированы, их подробные контракты предстоит определить.

## 19. Последовательность разработки

| Этап | Содержание |
|---|---|
| 0. Спецификации | Архитектура, контракты, ADR (текущий этап) |
| 1. Agent Core | Agent Runtime, Model Factory, Deep Agents, Fake LLM |
| 2. Расширяемость | Tools, Skills, Subagents, Application Profiles |
| 3. Миграция Empath | Перенос агентов и регрессии |
| 4. MLOps | RAG, Memory, Streaming, Security, Observability |
| 5. NimbusDesk | HTTP API, предметные инструменты и навыки |
| 6. Evaluation и Release | Эксперименты, нагрузка, отчёт, откат |

## 20. Покрытие требований ДЗ

| Раздел | Спецификации | Баллы |
|---|---|---:|
| Развёртывание | SPEC-15 | 0,75 |
| RAG | SPEC-07 | 1,25 |
| Агент и инструменты | SPEC-01, 03, 04, 05, 09 | 1,50 |
| Память | SPEC-06 | 1,00 |
| Надёжность и бюджеты | SPEC-08, 10 | 1,25 |
| Наблюдаемость | SPEC-11 | 1,25 |
| Эксперименты | SPEC-13 | 2,00 |
| Выпуск | SPEC-14 | 1,00 |
| Итого | | 10,00 |

Это проектное покрытие, а не оценка реализованного решения. Числа перенесены из предыдущего обсуждения и в рамках сохранения файла заново не проверялись по оригиналу задания.

## 21. Границы первой версии

| Первая версия | Отложено |
|---|---|
| Deep Agents Runtime | Множество новых runtime |
| Независимый выбор LLM | Автоматический выбор оптимальной модели |
| OpenAI-compatible API | Балансировка провайдеров |
| Tools Registry | Marketplace |
| Skills Registry | Визуальный редактор |
| Subagents | Сложные динамические иерархии |
| Application Profiles | Административный UI |
| PostgreSQL + pgvector | Распределённые хранилища |
| SSE | Другие протоколы streaming |
| Evaluation | Автоматическая оптимизация промптов |
| Docker Compose | Kubernetes |
| Контролируемый выпуск | Canary deployment |

## Статус и ограничения

Код Empath не изменён. Выбор pgvector, OpenTelemetry, структуры agent_core, очередности подключения провайдеров и сохранения AEF на переходный период — предварительные проектные решения. Совместимость конкретных версий Deep Agents и модельных адаптеров должна быть подтверждена интеграционными тестами. Примеры Python и YAML являются проектными контрактами, а не готовым проверенным кодом.

Следующая детализация: PLATFORM_ARCHITECTURE.md, AGENT_RUNTIME.md, LLM_PROVIDERS.md.
