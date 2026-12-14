# FINAL (2026-12-14)

- Сохранены все переданные измерения и реальные ошибки; полный отчёт и самостоятельный checksummed комплект.
- Исправлена обработка полного набора индексов judge steps и запрет подтверждения пустых оценок.
- Добавлено восстановление curated evidence без переиспользования старого кода; проверка точного producer manifest RC3.
- 27 host-тестов; frozen application 0.15.2 и протокол неизменны. Решение no_release, 15/16 валидных подтверждений; 12/12 обязательных holdout.
- Подробности: [FINAL_ACCEPTANCE](docs/FINAL_ACCEPTANCE.md).

## Submission 1.0.0 RC3

- Единый комплект; неизменный протокол приложения 0.15.2 и 144 исходные попытки.
- Компактный аудит, подтверждение одним вводом, подробности по запросу, отложенные записи не засчитываются.
- Совместимость с точными отпечатками RC1/RC2 для импорта live-измерений; новые offline-проверки выполняются заново.
- Руководство проверяющего и минимальный порядок выполнения.

# Submission 1.0.0 RC2

- Один самостоятельный комплект с фактическими 144 holdout-попытками и исходной AI-assisted разметкой; хэш-проверяемое восстановление рабочих копий.
- Команды для встроенного семантического аудита и исправления, без ручного JSON или внешних патчей; optional API judge для новых прогонов, отдельно сохраняющий методику и затраты.
- Консервативный gate требует подтверждённый аудит; неподтверждённые оценки не превращаются в PASS.
- Опциональный импорт только ранее полученных совместимых RC1 измерений (не программного кода).
- Методология, интерпретация и обновлённый последовательный RUN_TESTS.md. Замороженные исходники 0.15.2 не изменены.

## 1.0.0 RC1 — Submission package (frozen app 0.15.2)

- Добавлены последовательные targets сдачи, тестовые evidence, live load, deployment/reindex, controlled fault traces, rollback, release gate и report/package.
- Сохранены оригинальные файлы эксперимента, recovery и все предыдущие результаты. Никаких новых live-результатов не заявляется.

# 0.15.2 — Iteration 12b.2.2 Evaluation Recovery

- Serialize parallel startup; one bounded pre-request seed retry with durable failure journal and safe exception class extraction.
- Import exact interrupted 0.15.1 report; preserve 19 outcomes, archive one pre-request infrastructure failure, resume 29 missing attempts. Verify provenance before resume/comparison.
- Application and frozen treatment unchanged; disclose mixed scheduling. No generic infrastructure/safety override.
- Local 200 passed, 9 skipped; actual Docker recovery and timing pending.

# 0.15.1 — Iteration 12b.2.1 Evaluation Acceleration

- Bounded parallel runner with private worker networks and a shared encoder.
- Existing fresh mutable-state checks, progress, graceful stop, durable resume and matched execution-policy validation.
- Frozen prompts/datasets/criteria unchanged; preserved 0.15.0 dev evidence.
- 187 local tests passed, 9 skipped; live Docker/Kimi acceptance pending.

# 0.15.0 — Iteration 12b.2 (Baseline vs Candidate)

- Preserve original Baseline prompt/profile and historical dev report files; verify 46 source hashes, add 24 provisional assistant-assisted review records for 27 message steps.
- Add Candidate tool-selection and evidence-policy prompt; YAML selection path is the only agent configuration difference. No change to domain code, corpus, datasets, tools, memory, RAG, pricing or limits.
- Freeze experiment SHA-256 inputs and thresholds before final runs. Validate actual prompt fingerprint, preserve profile selection and same-run resume. Enforce at least two live repetitions on eval and own; allow explicit CASE selection for dev smoke.
- Add reviewed matched-run comparator with runtime/hash/split/repetition/reset validation, per-repeat/category and paired outcomes, strict fail-closed gates, JSON and Markdown outputs. Historical dev comparison is diagnostic only.
- Ten new tests. Actual local result 176 passed / 9 skipped (185 total). Offline lock and no-paid plans checked. Docker and real Candidate calls not run during authoring. Full holdout, load and release not yet done.

# 0.14.1 — Iteration 12b.1.1 (Evaluation Hardening)

- Evaluation-only model timeout 90 s, request deadline 120 s, worker read timeout 150 s. Production profile defaults unchanged; SDK retries disabled.
- Safe LLM success/error and exception class attributes, request exception and cause class, Jaeger export, error counters. No exception messages or response bodies in new diagnostics.
- Preserve bounded structured request/execution log metadata and service states before teardown. Explicit failure category and setup/cleanup timing.
- Optional `reuse` preserves only loaded BGE-M3; reset PostgreSQL, SQLite, application, seed and Jaeger with exact project-scoped volume names. Isolated remains default; additional initial-state checks fail closed.
- Durable attempt append with fsync, atomic summary replacement, manifest/runtime-checked resume, unique invocation names and same-run locking. Recorded failures remain counted.
- Plain/non-ANSI Compose progress requested via environment. Seven new automated tests; local 166 passed/9 skipped, offline lock validated. Docker and paid evaluation not run here.
- Prior failed smoke run remains diagnostic only; final baseline/candidate, load and release not yet done.

# 0.14.0 — Iteration 12b.1 (Evaluation Framework)

- Original dev/eval datasets preserved; 12 own scenarios and six explicit tool-argument annotations added.
- Isolated Compose per case/repetition, guarded real Kimi runner, SSE measurements, Jaeger correlation, DB snapshots and mechanical evaluation.
- Manual semantic rubric and review CLI with per-attempt evidence, no automatic or fabricated quality score.
- Evaluation-only source/version/chunk, memory ID and allowlisted tool metadata. Cost coverage, unknown versus known partial usage retained.
- Versioned baseline definition and run manifests; no candidate behavior change. Full comparison, load runner and release pending.
- 13 new tests; existing stale-vector pgvector integration test strengthened. Fixed pytest cache warning and stale API version. Third-party lock unchanged.
- Local 159 passed / 9 skipped; Docker/live acceptance pending.

# 0.13.3 — Iteration 12a.3: Observability Hardening

- Based on the user's actual 12a.2 archive, preserves locked dependency versions and numeric tool assertion, removes duplicate assert and excludes secrets.
- Attempt-scoped callback parenting, safe tool identity/outcome, trusted prompt fingerprint, configurable cost with cache details, fragmented SSE TTFT handling, Jaeger v3 metadata exporter.
- Five new tests. Local: 146 passed, 9 skipped. Full Docker run and live provider billing reconciliation pending.
- No database migrations or new dependencies. Evaluation, cross-user E2E and load tests remain.

# 0.12.0 — Iteration 11: NimbusDesk

- Separate authenticated HTTP teaching service with original service state, durable SQLite tickets and proposals.
- Domain tools, explicit confirmation, immutable proposal, owner checks, transactional write idempotency and simulated post-commit failure.
- NimbusDesk profile and prompt, six new tests; 103 passed, 9 skipped.
- No actual LLM, PostgreSQL or full deployment verified.

# 0.10.1 — Iteration 09b: Request Lifecycle & Idempotency

- PostgreSQL request journal (or volatile local memory); atomic key reservation, scoped replay, terminal status endpoint.
- JSON/SSE share idempotency namespace; only final committed response is replayed; failed/cancelled keys are not re-executed.
- Optional bounded stateless read-only JSON retry; persistent and streaming requests never retry whole graph.
- Explicit AnyIO dependency (already transitive); no new services. 85 passed, 8 skipped. PostgreSQL, SDK and real LLM not verified.
- Write confirmation, external idempotency, stale recovery, long-term memory and observability pending.

# 0.10.0 — Iteration 09: Security & Reliability foundation

- Bearer identity, fail-closed HTTP startup, scoped checkpoint namespace, tenant/operator retrieval.
- Explicit restricted seed opt-in; unchanged public defaults and original corpus.
- Request-local deadline, capacity, callback model/tool/repetition limits, input/output character guards, normalized errors; provider retries disabled.
- No new runtime dependencies. 78 passed, 7 skipped; actual SDK/DB/LLM, lockfile and lint not verified.
- Durable request journal, retries, confirmation/idempotency and long-term memory remain pending.

# 0.9.0 — Iteration 08: RAG

- Public-only pgvector retrieval, atomic seed, embedding configuration, sources and context character budget.
- Original homework corpus and optional RAG profile.
- 62 passed, 6 skipped; real DB/SDK not verified.

# Iteration 06 — 0.7.0

- FastAPI: health, JSON chat и native SSE adapter.
- Строгие HTTP-схемы, безопасные ошибки, request_id, локальный bind.
- 49 passed, 4 skipped; реальные SDK и инференс не проверены.

# Changelog — Empath 2.0

Журнал включает историю предыдущих архивов и текущей итерации. Версии приложения берутся из pyproject.toml.

## 0.6.0 — Iteration 05 / Subagents

Добавлена декларативная конфигурация субагентов, отдельный промпт, необязательная модель, явные списки Tools/Skills и объединение файлов навыков. Нативный task вместо собственного Supervisor. 40 тестов пройдены, 4 пропущены из-за SDK. Нет новых зависимостей.

## 0.5.0 — Iteration 04 / Skills

Добавлен один `SKILL.md`, список навыков в YAML и проверка зависимости от инструмента. Фабрика передаёт источник Skills, а CLI использует `build_input` для заполнения виртуальных файлов. Нет нового backend хоста, реестра или новых зависимостей. 29 тестов пройдены, 3 SDK-теста пропущены.

## 0.4.0 — документационное дополнение

Добавлены ARCHITECTURE.md, TESTING.md, CHANGELOG.md, подробный diff и описание изменений. Прикладной код и зависимости не менялись.

## 0.4.0 — Iteration 03

Добавлена независимая функция calculate_sum. AgentConfig ограничивает разрешённые имена и дубликаты; фабрика передаёт функцию через tools. В обоих профилях инструмент включён. Добавлены тесты SDK и проверка пустого списка. Новых зависимостей нет.

Добавлено 3 файлов, изменено 7, удалено 0.

## 0.3.0 — Iteration 02

CLI заменяет прямой вызов модели на invoke графа. Добавлена фабрика Deep Agents и внешний системный промпт. Python 3.13 закреплён в pyproject и .python-version; фабрика модели не меняется.

Добавлено 4 файлов, изменено 9, удалено 0.

## 0.2.0 — Iteration 01

Выделена фабрика модели, чтобы отделить модельный API от CLI; YAML и Pydantic обеспечивают выбор провайдера без изменения кода. Добавлены .env и два профиля. CLI вызывает модель непосредственно.

Добавлено 8 файлов, изменено 5, удалено 0.

## 0.1.0 — Iteration 00

Минимальный CLI, uv-проект, pytest, Ruff, pre-commit, Makefile и спецификации. Runtime-зависимостей нет.

## 0.8.0 — Iteration 07: Memory
- Optional PostgreSQL native checkpointing for HTTP conversations.
- UUID conversation_id in JSON and SSE, single-process concurrency guard.
- Local PostgreSQL Compose and restart integration test.
- 52 passed, 5 skipped; real database and SDK not verified in this environment.

## 0.10.2 — Iteration 09c

- Добавлены постоянные пользовательские факты, семантический поиск, версионные операции обновления/удаления и восстановление векторов.
- Новый опциональный профиль памяти, авторизованные HTTP endpoints и retrieval перед chat/SSE.
- 94 passed, 9 skipped; интеграция с PostgreSQL и SDK ещё не подтверждена. Нет новых зависимостей.
- Исторические упоминания фактов не стираются, это остаётся ограничением.

## 0.11.0 — Iteration 10: Observability
- Optional OpenTelemetry tracing and console metrics; Jaeger local viewer.
- ASGI latency/TTFT, journal and retrieval spans, model/tool callback lifecycle and reported usage.
- Metadata-only export; pricing explicitly unavailable pending tariff configuration.
- Three new telemetry tests; real graph/export end-to-end still pending.

## 0.13.0 — Iteration 12a: Deployment & Integration
- Shared non-root Docker image, explicit lock bootstrap, Compose stack with seed dependency and readiness.
- Separate disposable pgvector test service, Docker-based make test; local commands retained.
- Health reports provider metadata separately; no paid inference probes.
- Local-generation NimbusDesk profile, named persistent volumes, explicit destructive clean.
- 108 local tests passed, 9 skipped; Docker and uv.lock not verified (network timeout).

## 0.13.1 — Iteration 12a.1

- Moonshot provider, Kimi profile, metadata listing probe and 12 new regression cases.
- 120 passed, 9 skipped; full deployment pending.

## 0.13.2 — Iteration 12a.2: Local Embedding Provider

- Opt-in local BGE-M3 dense CPU service, pinned model revision, normalized 1024-dimensional vectors, private Compose overlay and weight cache.
- RAG and long-term memory use the same local HTTP client without OpenAI credentials; legacy OpenAI factory and fingerprints preserved.
- Atomic RAG reindex on changed fingerprint; explicit per-owner memory rebuild using existing dimension-agnostic tables.
- Local embedding readiness and synthetic real-model smoke command; safe deployment stage/exception class diagnostics; metadata-only embedding spans.
- 21 additional local cases, extended existing DB transition tests; 141 passed, 9 skipped. Real model/containers/lock resolution not verified here.
