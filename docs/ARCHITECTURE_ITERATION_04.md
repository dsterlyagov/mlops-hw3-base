# Empath 2.0 — актуальная архитектура

Версия приложения: **0.5.0 / Iteration 04**. Статус: учебный CLI, интеграционный код и unit-тесты готовы; SDK и внешний инференс требуют проверки. Этот документ описывает фактический код, а не обещанные возможности. Долгосрочные требования находятся в `specifications/EMPATH_2_ARCHITECTURE_SPEC_v0.1.md`; порядок наращивания — в `specifications/CLEAN_SCAFFOLD.md`. При расхождении исторических документов с текущим кодом для описания реализации используется настоящий документ, для целевых требований — спецификации с учётом решений Clean Start и Python 3.13.

## 1. Границы и принципы

Один Python-пакет, одна точка входа CLI, один агентный runtime. Нет AEF, ACL, Supervisor, PlanningExecutor, DI-контейнера, собственных реестров и микросервисов. Предметные функции не зависят от Deep Agents. Не создаём пустые модули заранее. Выбор провайдера определяется конфигурацией; новый нативный провайдер потребует изменения фабрики и схемы, а не предметной логики.

## 2. Компоненты и зависимости

```mermaid
flowchart TD
    U[Пользователь CLI] --> M[main.py]
    M --> C[config.py]
    Y[YAML + .env] --> C
    M --> A[agent/factory.py]
    C --> A
    P[prompts/system.md] --> A
    A --> F[llm/factory.py]
    A --> T[tools/example.py]
    A --> D[Deep Agents / LangGraph]
    S[skills/calculation/SKILL.md] --> A
    A --> V[Virtual files in graph state]
    V --> D
    F --> O[OpenAI или OpenAI-compatible ChatModel]
    O --> D
    D --> L[LLM API]
    D --> T
    T --> D
    D --> M
```

Стрелки отражают зависимости и обмен данными, не отдельные процессы. Deep Agents и LangGraph — сторонние библиотеки, а не код Empath.

| Модуль | Контракт | Ответственность |
|---|---|---|
| `main.py` | `main(argv) -> int` | Разбор CLI, вызов графа, вывод текста; 0 при успехе, 1 при обработанной ошибке, argparse 2 при неверных аргументах |
| `config.py` | `load_config(path) -> AppConfig` | Загрузка YAML, подстановка переменных окружения и валидация |
| `llm/factory.py` | `create_model(ModelConfig) -> BaseChatModel` | Создание модели и передача ключа, endpoint и параметров |
| `agent/factory.py` | `create_agent(AppConfig)` | Чтение промпта, выбор функций, настройка источника Skills и формирование входного payload |
| `tools/example.py` | `calculate_sum(a: float, b: float) -> float` | Детерминированное сложение без I/O |
| `skills/calculation/SKILL.md` | Agent Skills Markdown | Инструкции применения инструмента и формат ответа |
| `configs/*.yml` | `AppConfig` | Выбор модели и пользовательских инструментов |
| `prompts/system.md` | UTF-8 текст | Общие инструкции ассистента |

## 3. Конфигурация

`AppConfig` содержит обязательный `model` и необязательный `agent`. `ModelConfig`: `provider` строго `openai` или `openai_compatible`, непустые `name`, `api_key_env`, необязательный `base_url`, словарь `parameters`. Допустимые ключи параметров: `temperature`, `timeout`, `max_retries`, `max_tokens`; значения словаря отдельно типами не ограничены. Для совместимого API обязателен base_url, для OpenAI он запрещён. `AgentConfig`: `system_prompt` (по умолчанию `prompts/system.md`), `tools` (по умолчанию пустой список); допустимо только имя `calculate_sum`, дубликаты запрещены. `skills` — список имён, по умолчанию пуст; допустимо только `calculation`, без повторов, при наличии `calculate_sum`. Неизвестные поля моделей отклоняются.

`.env` загружается из корня проекта без перезаписи существующих переменных. `${NAME}` раскрывается рекурсивно в строковых значениях YAML; отсутствующее или пустое значение вызывает ConfigError. Относительный путь к YAML и системному промпту разрешается от корня исходного проекта, абсолютный допускается. Это доверенная локальная конфигурация, не интерфейс для непроверенного пользовательского ввода. Дистрибутив рассчитан на запуск из исходного репозитория; упаковка ресурсов в wheel не реализована.

```yaml
model:
  provider: openai_compatible
  name: ${LOCAL_MODEL}
  base_url: ${LOCAL_LLM_URL}
  api_key_env: LOCAL_LLM_API_KEY
  parameters:
    temperature: 0.2
    timeout: 60
    max_retries: 0
agent:
  system_prompt: prompts/system.md
  tools:
    - calculate_sum
  skills:
    - calculation
```

Ключ извлекается из переменной `api_key_env` на этапе создания модели, даже для локального API требуется непустое значение. OpenAI создаётся через `init_chat_model`, совместимый API — через `ChatOpenAI`. Значения по умолчанию фабрики: timeout 30, max_retries 0, могут быть переопределены. Это таймаут модели, не общий deadline агента. Переключение между двумя реализованными вариантами — YAML; GigaChat, Anthropic, Gemini и другие нативные адаптеры пока не реализованы. Поддержка tool calling зависит от модели и сервера; автоматической проверки capabilities нет.

## 4. Исполнение запроса

```mermaid
sequenceDiagram
    actor U as User
    participant CLI as main
    participant C as Config
    participant A as Agent Factory
    participant D as Deep Agents
    participant L as LLM
    participant T as calculate_sum
    U->>CLI: prompt + config
    CLI->>C: load_config
    C-->>CLI: AppConfig
    CLI->>A: build_input(config, prompt)
    A-->>CLI: messages + selected virtual files
    CLI->>A: create_agent
    A-->>CLI: graph
    CLI->>D: invoke(payload)
    Note over D,L: SDK discovers skill metadata; reads body via read_file on demand
    D->>L: messages + tool schemas
    opt Модель выбрала инструмент
        L-->>D: tool call
        D->>T: a, b
        T-->>D: result
        D->>L: ToolMessage
    end
    L-->>D: final message
    D-->>CLI: messages
    CLI-->>U: текст
```

Диаграмма — ожидаемый контракт, не измеренная трасса. CLI синхронный, одно обращение на запуск, без thread_id и checkpointer. Из результата берётся последнее сообщение; для списка блоков извлекаются строки и блоки type=text. Отдельной проверки, что последнее сообщение именно финальный AIMessage, нет. ConfigError отображается с безопасным диагностическим сообщением, прочие исключения заменяются общим сообщением. SSE, отмена, структурированные ошибки и журнал запросов отсутствуют.

## 5. Tools и безопасность

`calculate_sum` передаётся как обычная типизированная функция в `create_deep_agent(tools=...)`. Схему формирует SDK. При `tools: []` функция не передаётся. Выбор имени — явный условный оператор, не реестр и не динамический импорт. Модель сама решает, вызывать ли инструмент. Ответ «19» сам по себе не доказывает факт вызова: интеграционный тест проверяет ToolMessage и tool_call_id.

Встроенные возможности Deep Agents не отключаются списком пользовательских Tools. Явный файловый backend хоста и shell не подключены; безопасность фактического поведения SDK ещё не проверена. Нет аутентификации, tenant isolation, авторизации инструментов, подтверждения операций, идемпотентности, общего бюджета или защиты от prompt injection. CLI не предназначен для production. Не подключать изменяющие или привилегированные операции до реализации соответствующих политик.

## 6. Состояние реализации и дальнейшие границы

| Возможность | Сейчас | Следующий шаг |
|---|---|---|
| CLI, YAML, выбор LLM | Реализовано, unit-тесты | Проверить реальный API |
| Deep Agents | Фабрика реализована, SDK не проверен | Установка и интеграционный тест |
| Tools | Одна функция, unit-тесты | Проверка нативного цикла |
| Skills | Один навык, конфигурация и загрузка в StateBackend; SDK не проверен | Интеграционная проверка |
| Subagents | Не настроены приложением | Iteration 05 |
| API / SSE | Нет | Iteration 06 |
| Memory / checkpointing | Нет постоянной памяти | Iteration 07 |
| RAG | Нет | Iteration 08 |
| Security / reliability | Только базовая валидация | Iteration 09 |
| Observability | Нет | Iteration 10 |
| Empath / NimbusDesk | Нет предметных профилей | Iteration 11 |
| Evaluation / release | Только тесты кода | Iteration 12 |

Долгосрочные компоненты не являются частью текущего пакета. Следующая итерация: один явно настроенный Subagent. Не создавать Skill Registry без конкретной необходимости.

## 7. Зависимости и воспроизводимость

CPython >=3.13,<3.14; uv; setuptools. Диапазоны из pyproject.toml: deepagents >=0.7.49,<0.8; langchain и langchain-openai >=1,<2; pydantic >=2,<3; pyyaml >=6,<7; python-dotenv >=1,<2. Dev: pytest, ruff, pre-commit. Это заявленные диапазоны, не разрешённый набор зависимостей. `uv.lock` отсутствует. Установка SDK и совместимость диапазонов не подтверждены. Команды: `uv python install 3.13`, `uv lock`, `uv sync --locked`, `make test`, `make lint`. После установки проверить реальный tool calling и три SDK-теста. Секреты хранить в .env, не коммитить.

## 8. Проверка текущего пакета

Повторный запуск `python -m pytest -q -rs` на CPython 3.13.5: 29 passed, 3 skipped. Пропущены native tool schema, native agent tool cycle и native skill and tool cycle из-за отсутствия langchain_core/deepagents. Реальный LLM, uv lock, Ruff и pre-commit не проверены. Подробнее — `TESTING.md`. 

## 9. Skills: фактическая реализация

`build_input(config, prompt)` читает только выбранные локальные `SKILL.md`, преобразует текст штатной `create_file_data` и помещает его в `payload["files"]` по виртуальному пути `/skills/calculation/SKILL.md`. `create_agent` передаёт `skills=["/skills/"]` (родительский каталог) или `[]`. CLI передаёт payload в `invoke`. При выключенном навыке чтения и поля files нет. Не используется FilesystemBackend, не монтируется рабочая директория. Нет собственного парсера метаданных, реестра, механизма выбора навыков или дополнительных зависимостей.

Ожидаемая механика SDK: первоначально модели доступны имя и описание; полный текст читается через read_file по необходимости, затем модель может вызвать calculate_sum. Маркер `CALC:` присутствует только в теле навыка, поэтому используется для проверки раскрытия контекста. Скриптовая fake-модель проверяет последовательность и наличие маркера в ToolMessage, но не способность реальной модели самостоятельно выбрать навык. Содержимое файла передаётся в состояние графа сразу; это не означает передачи полного текста LLM на первом шаге.

Виртуальные файлы могут быть изменяемыми внутри текущего запуска; неизменяемость инструкций и авторизация не реализованы. Файл на диске агенту не предоставляется. Конфигурация и файлы навыков доверенные; дополнительные ресурсы references/scripts пока не загружаются. Нет постоянного checkpointer. Проверка синтаксиса frontmatter делегирована SDK; приложение проверяет чтение и непустое содержимое.

Документация SDK: https://docs.langchain.com/oss/python/deepagents/skills и https://reference.langchain.com/python/deepagents/backends/utils/create_file_data . Контракт сверялся с документацией, но версия SDK из pyproject не установлена в среде проверки.
