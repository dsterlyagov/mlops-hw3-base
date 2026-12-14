# Empath 2.0 — Iteration 12b.1.1 (0.14.1): Evaluation Hardening

Based on the exact 0.14.0 archive. Diagnostic run `20261213T135559Z-ba96fb` returned `agent_error` on the first Kimi call after 30.025 s, before retrieval, with total 30.994 s. The separate working JSON endpoint returned the correct answer. The factory default is 30 s; the precise provider exception was not observed, so the timeout explanation remains a hypothesis. No successful evaluation score is claimed.

## Upgrade and one-case smoke test

```bash
# From extracted empath-iteration-12b.1.1 directory
cp ../empath-iteration-12b.1/.env .env
chmod 600 .env
make test
make eval-plan CONFIG=baseline SPLIT=dev LIMIT=1
make eval CONFIG=baseline SPLIT=dev LIMIT=1 CONFIRM_LIVE=yes
```

Only the last command calls the paid provider. The original production profile remains unchanged. Evaluation uses `configs/nimbusdesk-kimi-eval.yml`, 90 s provider timeout, 120 s total agent budget and 150 s worker HTTP timeout. SDK retries remain disabled. No need to update the running production stack or regenerate the lock. The fresh evaluation project has no published ports and no production volumes.

Review `summary.json` and `attempts.jsonl` in the printed run directory. If `dev-01` succeeds mechanically, review the required facts and current source version manually. For the next smoke test, two repetitions of the same case in reuse mode verify that the encoder survives, databases are reset, and state checks remain clean:

```bash
make eval CONFIG=baseline SPLIT=dev LIMIT=1 REPEAT=2 MODE=reuse CONFIRM_LIVE=yes
```

Reuse is experimental and not the default: only the embedding process stays up; mutable services, DB volumes and trace storage are recreated each attempt. Do not mix modes in a final A/B comparison. If interrupted, resume with the **same** config, split, limit, repeat and mode, using `RESUME=<run-id>` and `CONFIRM_LIVE=yes`. Recorded failures are not retried automatically. Do not resume a 0.14.0 run with 0.14.1. See `evaluation/README.md` and `docs/TESTING.md`.

Authoring environment: 166 passed, 9 skipped, 175 total (7 new tests), offline lock check passed. Docker, live provider, and actual reuse speedup are unverified in this environment. No new dependencies, no production data migrations, no credentials or real reports in archive. Candidate and load testing remain future work.

## Historical 0.14.0 instructions (do not use for current run)

# Empath 2.0 — Iteration 12b.1 (0.14.0): Evaluation Framework

This version uses the user's accepted 0.13.3 base. It adds a reproducible evaluation runner without changing the model, agent prompt or business architecture. The original assignment cases (24 dev and 24 eval), 12 new own scenarios, baseline definition and manual grading rubric are in `evaluation/` and `configs/evaluation/`. **No actual evaluation score has been produced yet.** See `evaluation/README.md` for the full protocol.

## Upgrade and one-case smoke test

```bash
# From the extracted empath-iteration-12b.1 directory
cp ../empath-iteration-12a.3/.env .env
chmod 600 .env
make test
make eval-plan CONFIG=baseline SPLIT=dev LIMIT=1
make eval CONFIG=baseline SPLIT=dev LIMIT=1 CONFIRM_LIVE=yes
```

The last command makes a real paid Kimi request, and the agent may make multiple LLM calls. The runner uses a disposable separate Compose project and synthetic credentials, no production DB or API ports. The first run may download a separate embedding cache. Read the resulting path under `evaluation/reports/`, including `manifest.json`, `attempts.jsonl` and `summary.json`. Complete human review using `evaluation/review.py` before claiming quality. The existing production stack can stay on 0.13.3 during this smoke test; ordinary `make up` is only necessary if you want to update it to 0.14.0. Do not run `make clean`. The new archive does not include `.env` or generated reports. No lock regeneration or DB migration needed.

Authoring environment: 159 passed, 9 skipped; full Docker target 168 tests. Docker and real Kimi evaluation are not available in the authoring environment; validate on your Mac. Prior 0.13.3 had 155 passed on your Mac. Candidate, load runner and release gate are not yet implemented.

## Historical 0.13.3 and earlier instructions

### Empath 0.13.3 — Observability Hardening (historical)

## Upgrade from your tested 12a.2

Extract alongside the old directory. Keep the existing named volumes; back up important data first. Do not copy `.env` into any shared archive. This archive contains the existing dependency lock with only the project version changed. No need to regenerate the lock. Rotate exposed credentials before using them again; changing the database password requires a coordinated DB role update, not merely editing `.env`.

```bash
# Run inside the extracted empath-iteration-12a.3 directory.
cp ../empath-iteration-12a.2/.env .env  # adjust sibling name if needed
chmod 600 .env
make test
make up
make health
```

Ensure the active `.env` retains the Kimi/local BGE-M3 profile and Compose overlay. Optionally add the `EMPATH_LLM_PRICING` assignment from `.env.example` after reviewing the tariff assumptions. Use `make up` to recreate with changed environment. Do not print secret values. For new installation see the historical quick start below.

### Trace export

```bash
docker compose exec -T empath python -m empath.jaeger --url http://jaeger:16686 --operation 'POST /chat' --hours 1 > /tmp/empath-chat-133.json
docker compose exec -T empath python -m empath.jaeger --url http://jaeger:16686 --operation 'POST /chat/stream' --hours 1 > /tmp/empath-stream-133.json
```

Use a new chat and stream before exporting; Jaeger may contain old traces. See `docs/TESTING.md` for acceptance and limitations. Local authoring suite: 146 passed, 9 skipped; full Docker suite expected to contain 155 tests, not yet run on this release. User's prior 0.13.2 had 150 passed.

---

## Historical 12a.2 instructions (reference only)

# Empath 2.0 — Iteration 12a.2 (0.13.2): Kimi + local BGE-M3

## Current quick start (macOS/Linux, Docker Desktop / Compose v2)

The 12a.1 stack built successfully on the user's Mac, but `seed` failed with OpenAI HTTP 429 (`You have no credits remaining`). This version adds an opt-in local CPU embedding service for both RAG and long-term memory; the Kimi generation profile and original OpenAI profiles remain available. No OpenAI API key or account balance is required for the new profile. Kimi generation still uses a paid cloud API; retrieved facts and documents may be sent to Kimi in prompts. Use synthetic data.

### Upgrade from 12a.1

Stop the old project from its directory with `docker compose down` (no `-v`). Back up important state before upgrading. Extract 12a.2 alongside 12a.1. In the new directory, **do not overwrite the old directory or delete volumes**. Copy your existing `.env` rather than printing keys. Keep the existing POSTGRES_PASSWORD and auth mapping. If no previous deployment, use `cp .env.example .env`, fill `KIMI_API_KEY` and `EMPATH_AUTH_TOKENS` (opaque random token, Alice / aurora / user), then select the new profile.

```bash
# Run inside empath-iteration-12a.2; prior directory is assumed to be a sibling.
cp ../empath-iteration-12a.1/.env .env
chmod 600 .env
unset EMPATH_CONFIG COMPOSE_FILE
# macOS: remove old active assignments without printing secrets.
sed -i '' -E '/^[[:space:]]*(export[[:space:]]+)?(EMPATH_CONFIG|COMPOSE_FILE)[[:space:]]*=/d' .env
printf '\nCOMPOSE_FILE=compose.yml:compose.embeddings.yml\nEMPATH_CONFIG=configs/nimbusdesk-kimi-local.yml\n' >> .env
```

On Linux use `sed -i -E` rather than `sed -i '' -E`. These commands assume ordinary one-line dotenv assignments. Make sure `KIMI_MODEL=kimi-k3`, `KIMI_BASE_URL=https://api.moonshot.ai/v1`, `KIMI_REASONING_EFFORT=low`, `KIMI_API_KEY` and existing auth/password remain set. `OPENAI_API_KEY` and `EMBEDDING_MODEL` may be removed (or left empty) for this profile: the local model identity and dimension are fixed in the profile. Avoid duplicate active assignments and conflicting exported variables. Compose reads `COMPOSE_FILE` from `.env` on macOS/Linux (colon-separated paths); shell variables have priority.

```bash
grep -E '^(EMPATH_CONFIG|COMPOSE_FILE|KIMI_MODEL|KIMI_REASONING_EFFORT)=' .env
docker compose config --services
```

Expect the service `embeddings` in addition to `postgres`, `jaeger`, `nimbusdesk`, `seed`, `empath` (test-profile services may also be listed). No secrets are printed. On the first build allow network access to Debian, PyPI, PyTorch CPU wheels, Docker registries and Hugging Face. BGE-M3 dense safetensors weights are about 2.27 GB, excluding packages and cache overhead. As a starting estimate allow several GB of Docker RAM (e.g. 8 GB if the host has sufficient RAM) and at least 8–10 GB free disk; actual resources and startup duration are unmeasured. Linux amd64 and arm64 build branches are provided, but not tested here. The Python version remains 3.13.5 for both app and embeddings.

### Phase 1: boot only the embedding model

```bash
docker compose up -d --build --wait --wait-timeout 900 embeddings
make embedding-check
```

A successful smoke check reports `status: ok`, model `BAAI/bge-m3`, revision `9a0624b896d81da7492a910ffa53731274b6cf3d`, `dimensions: 1024`, `vector_count: 3`, and two example cosine scores. It verifies nonzero finite unit vectors and exact metadata; the rank of one relevant pair is reported rather than used as a quality gate. This is actual CPU inference against synthetic Russian/English examples, not a full retrieval benchmark. Check failure logs with `docker compose logs --tail=100 embeddings`; if still downloading, inspect the logs before retrying. Do not remove the cache volume. `make embedding-check` requires the local overlay and running container.

### Phase 2: start the full project

```bash
make lock
make up
docker compose ps -a
make health
```

`seed` waits for PostgreSQL and the local encoder health, builds a new index if the fingerprint changed, and must exit 0. `empath` starts after successful seed, healthy NimbusDesk/PostgreSQL/encoder, and started Jaeger. `make health` includes `rag_embeddings` and `memory_embeddings` metadata checks; LLM metadata is separately reported, not proof of generation. `uv.lock` is not shipped; your 12a.1 lock was generated successfully but is not available in this package. The app dependency list is unchanged, with the project version bumped. Regenerate the lock for 0.13.2, then preserve it. The separate embedding image pins direct package versions; its transitive dependencies and base image digests are not locked.

```bash
# Set EMPATH_TOKEN to the existing auth token privately, e.g. read -s in zsh/bash.
curl -fsS -X POST http://127.0.0.1:8000/chat \
  -H "Authorization: Bearer $EMPATH_TOKEN" -H 'Content-Type: application/json' \
  -d '{"prompt":"Какой у нас текущий тариф?"}'
curl -N -X POST http://127.0.0.1:8000/chat/stream \
  -H "Authorization: Bearer $EMPATH_TOKEN" -H 'Content-Type: application/json' \
  -d '{"prompt":"Как можно увеличить лимит хранилища?"}'
```

Swagger: http://127.0.0.1:8000/docs; Jaeger: http://127.0.0.1:16686. `make test` uses a disposable separate DB and fake provider responses, never paid Kimi calls. `make down` preserves the old and new named volumes. Do not use `make clean CONFIRM=yes` or `down -v` to troubleshoot.

### Migration / rollback

The existing schema uses unconstrained `vector` columns, not `vector(1536)`. No ALTER TABLE or destructive migration is required. RAG `seed` atomically replaces the whole snapshot on a changed embedding fingerprint. It will not compare new vectors against old ones. Existing facts remain in `memory_facts`; incompatible fingerprints are excluded from search. If there are old facts, run `POST /memory/rebuild` with the respective user's Bearer token to recompute that owner's non-deleted facts. Text, IDs, versions, conversations and NimbusDesk records are preserved; tombstones stay deleted. Rebuild uses the existing transaction and can be slow for large user stores. In the user's failed first seed, no successful index was reported, so an empty/rolled-back index is expected but not independently verified. Do not assume there are no old facts if the volume was reused.

To switch back: stop the stack without `-v`, choose the original `EMPATH_CONFIG=configs/nimbusdesk-kimi.yml` and remove the active `COMPOSE_FILE` assignment (also unset exported values); configure a funded OpenAI embedding key and `EMBEDDING_MODEL=text-embedding-3-small`; rerun `make up` and rebuild any affected owners' facts. The previous index snapshot is not retained after a successful seed; rollback regenerates it. The local weight cache persists. No automatic fallback to a paid API is implemented.

### Evidence and limits

Python 3.13.5 local suite: 141 passed, 9 skipped. The new HTTP contract tests execute the real local service routes using a fake encoder and check both RAG and memory profile settings, batch ordering, dimensions, fingerprints and redacted errors. Four DB and five real SDK tests skipped. Docker CLI, model weights, real BGE-M3 inference, the embedding image dependency resolution and the full Kimi application are not verified here. User's earlier live Kimi, tool calling and Deep Agents smoke results are recorded in prior docs. Next run the Phase 1 command and examine output before proceeding. See `docs/ARCHITECTURE.md`, `docs/CHANGES.md`, `docs/TESTING.md`, `docs/iteration-12a.1-to-12a.2.diff`.

---

## Historical documentation (not the current launch instructions)

# Empath — Iteration 12a (0.13.0): Deployment & Integration

## Docker Compose — current instructions (supersede all inherited instructions)

Requirements: Docker Engine/Desktop with Compose v2, BuildKit, make and network access to image registries/PyPI. No host Python or uv needed. Use synthetic teaching data; loopback-only HTTP, no production TLS. Model must support streaming and tool calling; use a suitable context window (start with >=32k tokens, verify against actual prompt size). Configure independent embeddings with the selected dimensions.

```bash
cp .env.example .env
```

Edit `.env`: set `LLM_MODEL`, `OPENAI_API_KEY`, `EMBEDDING_MODEL`, `POSTGRES_PASSWORD` (URL-safe letters/digits/_/-), and `EMPATH_AUTH_TOKENS` (JSON mapping random >=24-character opaque tokens to identities from data/service_state.json). Generate tokens e.g. `openssl rand -hex 32`. Example identity alice / aurora / user. Do not commit actual tokens. Set `EMPATH_INCLUDE_RESTRICTED=1` only if you permit sending the synthetic restricted corpus to the configured embedding provider. Default is public only. The cloud profile also sends retrieved personal facts to the LLM; do not use real sensitive data in this demo.

```bash
make up
make health
```

`make up` creates a real uv.lock using a Docker BuildKit export if absent, builds the shared image and waits for services. This release has no uv.lock because PyPI access timed out during preparation. The first build therefore needs internet and resolves dependencies once; retain/commit the generated lock for subsequent reproducible builds. Inspect it and run tests before accepting it. `make lock` explicitly regenerates it; ordinary builds use `uv sync --locked`. Direct `docker compose up -d --build --wait` requires a generated lock first. Image tags pin Python/uv/Jaeger versions; pgvector:pg17 is a mutable major tag, not a digest pin. No container build was executed here.

Endpoints: http://127.0.0.1:8000/docs, http://127.0.0.1:8000/health, http://127.0.0.1:16686. PostgreSQL host port 5433 is retained for local development; inside Docker use postgres:5432. NimbusDesk is private (nimbusdesk:8001). `make health` checks the API, database/index compatibility, NimbusDesk and Jaeger UI, and reports `llm_metadata` separately (model GET metadata only, not proof of inference or tool calling; some compatible providers do not implement this endpoint). Failure of model metadata alone does not set a nonzero exit code. Health is not an end-to-end evaluation. Jaeger data is ephemeral.

```bash
export EMPATH_TOKEN=YOUR_TOKEN_FROM_ENV
curl -fsS -X POST http://127.0.0.1:8000/chat \
  -H "Authorization: Bearer $EMPATH_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Какой у нас тариф?"}'
make test  # containerized tests, separate disposable test-db, no paid calls
make seed  # idempotent reindex, does not touch tickets
make down  # preserves both application volumes
```

`make logs`, `make restart`, `make health` manage the running stack. `make clean CONFIRM=yes` destroys this Compose project's volumes (dialog history, memory, journal, index, proposals and tickets); do not use for upgrades. The Compose project is now explicitly named `empath`: volumes from old directory-derived project names are not automatically migrated. Back up and restore/migrate them deliberately before changing the project name. Changing POSTGRES_PASSWORD after initialization does not change the existing database password. Use a backup before updating images. Do not run multiple Empath replicas/workers until distributed guards exist.

Local model: set `EMPATH_CONFIG=configs/nimbusdesk-local.yml`, `LOCAL_MODEL`, `LOCAL_LLM_URL` (e.g. remote RunPod endpoint or `http://host.docker.internal:8080/v1` on Docker Desktop), `LOCAL_LLM_API_KEY`; embeddings remain independent and cloud-configured in that profile. For Linux host-local endpoints add a host-gateway mapping or use a routable address. GPU inference is external, no GPU required for Empath itself. `make seed-local`, `make test-local`, `make serve` and `make nimbus-up` retain the host development flow (requires uv, configured host DSN and lock). `make eval` and `make load` are planned for 12b, not implemented here.

Verified locally: 108 passed, 9 skipped (Python 3.13.5); no Docker daemon/CLI, no real SDK/DB integration or LLM calls. See docs/TESTING.md.

## Historical local-development instructions (not current Compose commands)

# Empath — Iteration 11 (0.12.0)

## NimbusDesk local demo

Install with Python 3.13, `uv lock` and `uv sync --locked`. Copy `.env.example` to `.env` and configure LLM, embeddings, database and matching `EMPATH_AUTH_TOKENS` in both processes. For example generate a random token and map it to `{"user_id":"alice","tenant_id":"aurora","role":"user"}` as described in the inherited instructions below. The domain service accepts only identities in the supplied service state. Use synthetic data and loopback only.

```bash
make db-up
make seed SEED_FLAGS=--include-restricted
make trace-up  # optional
make nimbus-up  # terminal 1, port 8001
make serve CONFIG=configs/nimbusdesk.yml  # terminal 2, port 8000
```

```bash
curl -fsS http://127.0.0.1:8001/health
curl -fsS -H "Authorization: Bearer $EMPATH_TOKEN" http://127.0.0.1:8001/account
curl -fsS -X POST http://127.0.0.1:8000/chat -H "Authorization: Bearer $EMPATH_TOKEN" -H 'Content-Type: application/json' -d '{"prompt":"Подготовь обращение: медленная загрузка файла"}'
curl -fsS -H "Authorization: Bearer $EMPATH_TOKEN" http://127.0.0.1:8000/nimbusdesk/proposals/latest
```

Inspect the draft, copy its `proposal_id` into `PID`, and explicitly confirm it:

```bash
curl -sS -X POST http://127.0.0.1:8000/nimbusdesk/confirm -H "Authorization: Bearer $EMPATH_TOKEN" -H 'Content-Type: application/json' -d "{\"proposal_id\":\"$PID\",\"idempotency_key\":\"demo-001\"}"
```

Repeat the identical confirmation to receive the same ticket_id. Set `NIMBUS_LOST_RESPONSE=1` for the domain service to simulate 503 after commit; the next identical confirmation returns the stored ticket. This is not a literal TCP disconnect. One pending proposal per identity across dialogs; a new draft invalidates the old. Generated SQLite data is in `data/nimbus.sqlite3` by default; retain this file across restarts. Deleting it resets the teaching service and destroys newly created tickets. The agent does not have a ticket creation callable; explicit HTTP confirmation creates the ticket. Domain calls have individual 5-second HTTP timeouts, not a shared request deadline. No production TLS or containerized domain service yet.

Actual tests: 103 passed, 9 skipped. See docs/TESTING.md. No paid LLM calls.

## Inherited platform instructions

> Текущая версия: 0.11.0 / Iteration 09c. Новый раздел в конце документа дополняет предыдущие итерации.

# Iteration 09b — Request Lifecycle & Idempotency (0.10.1)

This section supersedes the previous iteration instructions where they conflict. Full installation/auth/DB instructions follow below.

Use a unique `Idempotency-Key` for each logical request and reuse it with the identical JSON body after an uncertain response. No key means an independent execution.

```bash
curl -X POST http://127.0.0.1:8000/chat \
  -H "Authorization: Bearer $EMPATH_TOKEN" \
  -H 'Idempotency-Key: example-request-001' \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Сложи 12 и 7"}'
# Repeat the exact command: same request_id and final response, no new graph.
curl -H "Authorization: Bearer $EMPATH_TOKEN" \
  http://127.0.0.1:8000/requests/REPLACE_WITH_REQUEST_ID
```

The same key/body can replay through `/chat/stream`. The completed replay has no artificial deltas. Changing the body returns 409. Running/failed/cancelled requests also return 409 for the same key. A fresh key is a new logical execution; do not use it blindly for an uncertain write. With `EMPATH_DATABASE_URL` the journal is created at API startup in PostgreSQL. Without it results are only retained in process memory. The optional `max_readonly_attempts` in `EMPATH_LIMITS` (1–3, default 1) enables retries only for stateless read-only JSON. Do not enable insecure local mode on a public interface. See [architecture](docs/ARCHITECTURE.md), [changes](docs/CHANGES.md), [tests](docs/TESTING.md). 85 tests passed, 8 skipped; live SDK/DB not verified.

---

## Previous setup instructions (Iteration 09)

# Empath — Iteration 09 (0.10.0): Security & Reliability

Python 3.13, uv, Deep Agents. Минимальная агентная платформа с CLI, HTTP/SSE, конфигурируемым LLM, Tools, Skills, Subagents, PostgreSQL checkpoints и pgvector RAG. В этой итерации добавлены HTTP Bearer auth, identity-scoped threads, tenant/role retrieval, deadline и бюджеты. Только локальный учебный стенд. Интеграция SDK и БД пока не подтверждена в среде разработки.

## Быстрый запуск
```bash
uv python install 3.13
uv lock
uv sync --locked
cp .env.example .env
```
В `.env` заполните `LLM_MODEL` и `OPENAI_API_KEY` либо `LOCAL_MODEL`, `LOCAL_LLM_URL`, `LOCAL_LLM_API_KEY`. Модели должны поддерживать tool calling. Не коммитьте `.env`. CLI остаётся доверенным локальным инструментом: публичный RAG, без HTTP auth и общих HTTP-бюджетов. Пример:
```bash
make run PROMPT='Сложи 12 и 7'
make run CONFIG=configs/local.yml PROMPT='Сложи 12 и 7'
```

## HTTP: обязательная настройка auth
Сгенерируйте случайный токен и сконфигурируйте identity (пример для синтетического tenant Aurora):
```bash
export EMPATH_TOKEN="$(uv run --locked python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export EMPATH_AUTH_TOKENS="$(uv run --locked python -c 'import os,json; print(json.dumps({os.environ["EMPATH_TOKEN"]:{"user_id":"alice","tenant_id":"aurora","role":"user"}}))')"
make serve
```
Другой терминал должен иметь тот же `EMPATH_TOKEN` (передайте безопасным способом, не коммитьте и не публикуйте). Вариант: положить JSON mapping в локальный `.env` одной строкой. Для второго пользователя или оператора добавьте отдельный случайный токен с нужными полями. Перезапустите API после изменения mapping. Если auth не задан, запуск не состоится. Явный `EMPATH_INSECURE_LOCAL=1` без токенов разрешает старый dev-режим на loopback, исключительно для синтетических данных. Токены имеют приоритет над dev-режимом.
```bash
curl http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/chat \
  -H "Authorization: Bearer $EMPATH_TOKEN" \
  -H 'Content-Type: application/json' -d '{"prompt":"Сложи 12 и 7"}'
curl -N http://127.0.0.1:8000/chat/stream \
  -H "Authorization: Bearer $EMPATH_TOKEN" \
  -H 'Content-Type: application/json' -d '{"prompt":"Сложи 12 и 7"}'
```
Swagger: http://127.0.0.1:8000/docs. Bearer заголовок необходим на /chat и /chat/stream. SSE `message.delta` предварительный, `message.completed` авторитетный; `request.failed` означает неуспешное завершение, без автоматического retry. Сетевой disconnect пока не проверен. Запускайте один Uvicorn worker.

## Постоянная память и RAG
```bash
make db-up
export EMPATH_DATABASE_URL=postgresql://empath:empath_local@127.0.0.1:5433/empath
```
DSN можно задать в `.env`. Сохраняйте `conversation_id` из JSON или SSE `request.started` и передавайте его в следующем запросе вместе с новой репликой и прежней идентичностью. Без DSN stateless, UUID в запросе даст 503. Новый auth namespace не читает старые локальные checkpoints; данные не удаляются и не мигрируются. `make db-down` сохраняет volume. Сделайте backup перед сменой образа/схемы; не выполняйте down -v.

Для RAG дополнительно задайте `EMBEDDING_MODEL=text-embedding-3-small` и ключ в `.env`. `make seed` индексирует только публичные документы. Для синтетического корпуса задания, если разрешено передавать его закрытые документы вашему embedding-провайдеру:
```bash
make seed SEED_FLAGS=--include-restricted
make serve CONFIG=configs/rag.yml
```
При смене режима повторный seed перестраивает снимок. Вызов /chat с токеном использует public + доступные по tenant/role документы. CLI остаётся public-only. Для совместимого локального embedding API задайте rag.base_url, rag.embedding_model, rag.api_key_env, rag.dimensions в YAML. Seed и запросы к облачному API могут быть платными. Проверьте, что провайдер вправе обрабатывать данные.

## Бюджеты
По умолчанию HTTP: 60 секунд, 8 активных запросов, 32 шага графа, 12 model calls, 16 tool calls, 3 повтора одного имени/входа, 120000 символов входа одного модельного вызова, 12000 символов вывода. Изменение через `EMPATH_LIMITS` JSON, например:
```bash
export EMPATH_LIMITS='{"timeout_seconds":30,"max_concurrency":4,"max_model_calls":8}'
```
Model parameters.max_tokens по умолчанию 2000, диапазон 1–8192, retries отключены. Лимиты по символам не заменяют токены/стоимость. Callback limits требуют подтверждения настоящим SDK; HTTP timeout не гарантирует прекращения удалённого инференса. Успешные и ошибочные JSON/SSE контракты см. в архитектуре.

## Проверки и документация
```bash
make test
make lint
uv run --locked pytest -q tests/test_security.py tests/test_reliability.py -rs
```
Фактический результат среды: 78 passed, 7 skipped; uv.lock не сформирован, реальный LLM/SDK/DB не проверены. См. [TESTING](docs/TESTING.md) для запуска опциональных тестов. [Актуальная архитектура](docs/ARCHITECTURE.md), [изменения](docs/CHANGES.md), [diff](docs/iteration-08-to-09.diff), [changelog](CHANGELOG.md), [Clean Scaffold](docs/specifications/CLEAN_SCAFFOLD.md), [долгосрочная архитектура](docs/specifications/EMPATH_2_ARCHITECTURE_SPEC_v0.1.md).

## Что ещё не готово
Durable request journal, idempotency_key, корректная фиксация незавершённых реплик, повтор 429/5xx, общие токенные лимиты, междиалоговая память, предметный HTTP API NimbusDesk с proposal/confirmation и идемпотентными write tools, полноценные security policies для встроенных tools, observability/evaluation/release. Следующая итерация — завершение reliability и затем наблюдаемость. Не использовать стенд в production.

## Iteration 09c: долговременная память (0.11.0)

Для памяти нужен PostgreSQL с pgvector, Bearer token и настроенный embedding API. Используйте существующие инструкции `make db-up`, настройку `.env` и токена. `make seed` загружает базу знаний для RAG; память создаёт свою таблицу при первой операции, отдельный seed не нужен. Запуск:

```bash
make serve CONFIG=configs/memory.yml
```

Запишите факт (явная авторизованная команда):

```bash
curl -X POST http://127.0.0.1:8000/memory/facts \
 -H "Authorization: Bearer $EMPATH_TOKEN" -H 'Content-Type: application/json' \
 -d '{"content":"Предпочитаю краткие ответы"}'
```

Сохраните возвращённый `id` (UUID) и `version`. Поиск:

```bash
curl -X POST http://127.0.0.1:8000/memory/search \
 -H "Authorization: Bearer $EMPATH_TOKEN" -H 'Content-Type: application/json' \
 -d '{"query":"Какой формат ответа я предпочитаю?"}'
```

В `POST /chat` и `/chat/stream` профиль памяти извлекает релевантные факты автоматически. Новый диалог с тем же токеном использует те же факты. Обновление: `PUT /memory/facts/$FACT_ID`, JSON `{"content":"Предпочитаю подробные ответы","version":1}`. Удаление: `DELETE /memory/facts/$FACT_ID?version=2`. Для обоих передайте Bearer, для PUT также Content-Type. Перестроение: `POST /memory/rebuild` с Bearer, без тела. После смены embedding-модели выполните rebuild для каждого владельца.

Память выключена в прежних профилях; в анонимном локальном режиме она недоступна. Не отправляйте чувствительные реальные данные в демонстрационный облачный профиль. Удаление факта не переписывает старые диалоги, checkpoints и журнал ответов. Это не гарантия полного удаления из всех контекстов. CRUD не является идемпотентным для POST. См. [архитектуру](docs/ARCHITECTURE.md), [изменения](docs/CHANGES.md), [проверки](docs/TESTING.md).

## Iteration 10: Observability
Version 0.11.0. After `uv lock && uv sync --locked`, start `make trace-up` and set:
```sh
export EMPATH_OTEL=1
export OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://127.0.0.1:4318/v1/traces
make serve CONFIG=configs/memory.yml
```
Use existing authenticated chat commands. Visit http://127.0.0.1:16686 and search service `empath`. Metrics export to stdout (Jaeger does not accept metrics). Capture server stdout/stderr for experiments. `pytest -q tests/test_observability.py` exercises the real SDK without a network. See docs/ARCHITECTURE.md for boundaries and gaps; no real model, Docker or PostgreSQL integration run was performed in the build environment.
## Iteration 12a.1 — Moonshot (0.13.1)

Select `EMPATH_CONFIG=configs/nimbusdesk-kimi.yml` in `.env`, set `KIMI_API_KEY`, and retain `KIMI_MODEL=kimi-k3`, `KIMI_BASE_URL=https://api.moonshot.ai/v1`, `KIMI_REASONING_EFFORT=low`. The profile still requires `OPENAI_API_KEY` and `EMBEDDING_MODEL=text-embedding-3-small` for RAG and long-term memory. `LLM_MODEL` is not used by this profile. Set valid authentication tokens and database settings as before. Run `make lock` (also when upgrading an existing lock), `make up`, `make health`. If switching a running deployment, use `make up`, not merely `make restart`, so Compose applies the changed environment and image. No volume deletion needed when embeddings are unchanged.

The `moonshot` provider selects the external `langchain-moonshot` ChatMoonshot adapter; no custom model wrapper. Only low/high/max reasoning effort is allowed; defaults to low. Existing timeout, max_tokens and zero retries remain. Compose already passes `.env` to seed and empath; image tags updated. Metadata probe uses GET /models and checks the requested ID. NimbusDesk, graph, memory, RAG and embedding factory unchanged. The external package range >=0.1.0,<1 must be resolved together with the existing runtime dependencies; exact versions of the user's successful smoke test were not captured.

User-provided terminal evidence: raw API generation, tool roundtrip and SSE passed; ChatMoonshot invoke/tool roundtrip passed; Deep Agents async invoke and message streaming passed with a fake get_account tool. These were isolated tests, not the packaged application. Local package regression: 120 passed, 9 skipped, Python 3.13.5. New tests mock the adapter constructor and HTTP metadata endpoint; no live credentials used. Full Docker deployment, PostgreSQL checkpoints with Kimi, streaming usage deduplication (API emits usage twice), dependency resolution and native SDK tests remain unverified. No lockfile generated. No actual provider prices or performance claims.
