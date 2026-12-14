# Empath — актуальная архитектура 0.6.0 / Iteration 05

## 1. Границы

Один Python-пакет, CLI, Python 3.13, uv. Нативный Deep Agents / LangGraph; нет AEF, собственного графа, Supervisor, DI, API или постоянного состояния. Целевая архитектура в specifications/ не является описанием реализованного кода.

```mermaid
flowchart TD
    U[CLI main.py] --> C[config.py: YAML + env]
    C --> F[agent/factory.py]
    F --> M[llm/factory.py]
    F --> P[Prompts]
    F --> V[StateBackend: skill files]
    F --> A[Deep Agents parent]
    M --> A
    M --> S[Calculation subagent]
    A -->|task| S
    S -->|Tool call| T[calculate_sum]
    T --> S
    S -->|Task result| A
    V --> A
    V --> S
    A --> U
```

## 2. Контракты и ответственность

| Компонент | Контракт | Назначение |
|---|---|---|
| main.py | main(argv) -> int | Загрузка конфигурации, build_input, create_agent, invoke, вывод текста; 0/1 и argparse 2 |
| config.py | load_config(path) -> AppConfig | YAML, .env без override, подстановка переменных и Pydantic |
| llm/factory.py | create_model(ModelConfig) | Стандартная chat model OpenAI или OpenAI-compatible; ключ из env |
| agent/factory.py | create_agent(AppConfig) | Сборка нативного графа, без собственной оркестрации |
| agent/factory.py | build_input(config, prompt) | Сообщение пользователя и объединение выбранных файлов Skills |
| tools/example.py | calculate_sum(a, b) | Чистая функция без I/O |
| prompts/system.md | UTF-8 | Общие инструкции |
| prompts/calculation.md | UTF-8 | Специализация арифметики |
| skills/calculation/SKILL.md | Agent Skills | Процедура вызова calculate_sum и формат CALC |

## 3. Конфигурация и модели

AgentSettings содержит общие поля system_prompt, tools, skills; AgentConfig добавляет список SubagentConfig. SubagentConfig добавляет имя, описание, собственный промпт и необязательный ModelConfig. Это только Pydantic-схемы, не собственные runtime-классы. Имена уникальны, general-purpose зарезервирован, вложенные subagents не принимаются, неизвестные поля запрещены. Для calculation требуется calculate_sum у того же агента. Пустые списки tools/skills передаются явно, чтобы не полагаться на наследование прикладных tools. При отсутствии model поле не передаётся SDK; при наличии создаётся отдельная модель существующей фабрикой. Новые зависимости не добавлены.

## 4. Исполнение делегирования

```mermaid
sequenceDiagram
    participant U as CLI
    participant P as Parent graph
    participant S as Calculation subagent
    participant T as calculate_sum
    U->>P: invoke(messages, files)
    P->>S: task(description, subagent_type)
    S->>S: skill metadata / read_file (optional)
    S->>T: calculate_sum(12, 7)
    T-->>S: 19
    S-->>P: task result
    P-->>U: final message
```

Это ожидаемый поток, не измеренная трасса. SDK управляет циклом и контекстом; пользовательская конфигурация не гарантирует, что модель выберет делегирование. Синхронный task ожидает результат. Изоляция истории субагента обеспечивается штатным поведением SDK и пока не проверена. Встроенный general-purpose может остаться активным. Общий бюджет, ограничения глубины SDK, подтверждения и трассировка ещё не реализованы.

## 5. Skills и границы доверия

Файлы выбранных навыков родителя и детей объединяются и дедуплицируются в payload files; родитель и субагент с включённым calculation используют /skills/. Пока имеется ровно один навык. Отдельный список skills управляет настройкой middleware, но не гарантирует запрет чтения файла через встроенные инструменты. Для настоящей изоляции потребуются permissions/backend и тесты; при расширении каталога необходимо разделить источники по агентам. Виртуальные файлы могут меняться внутри графа. Хостовая файловая система и shell не подключаются приложением. YAML и промпты — доверенные локальные файлы, не пользовательский ввод.

## 6. Обработка ошибок и ограничения

ConfigError для отсутствующей конфигурации, ключей, пустых/отсутствующих промптов и навыков; CLI не выводит исходное исключение SDK. Нет retries сверх конфигурации модели, общих deadline, потокового API, постоянной памяти, авторизации и RAG. Реальный SDK не установлен; unit-тесты проверяют передаваемые контракты, не исполнение SDK. См. TESTING.md.

## 7. Следующая итерация

API & Streaming: минимальный HTTP endpoint и SSE; не создавать отдельные сервисы, БД или универсальный AgentRuntime заранее.

Документация SDK: https://docs.langchain.com/oss/python/deepagents/subagents и https://docs.langchain.com/oss/python/deepagents/skills.
