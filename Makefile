CONFIG ?= configs/default.yml
EVAL_CONFIG = $(if $(filter configs/default.yml,$(CONFIG)),baseline,$(CONFIG))
PROMPT ?= Hello
.PHONY: sync lint format test run

sync:
	uv sync --locked

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

format:
	uv run --locked ruff format .

test-local:
	uv run --locked pytest

run:
	uv run --locked python -m empath.main --config $(CONFIG) "$(PROMPT)"

.PHONY: serve
serve:
	EMPATH_CONFIG=$(CONFIG) uv run --locked uvicorn empath.api:app --host 127.0.0.1 --port 8000

.PHONY: db-up db-down
db-up:
	docker compose up -d --wait postgres

db-down:
	docker compose down

RAG_CONFIG ?= configs/rag.yml
.PHONY: seed
seed-local:
	uv run --locked python -m empath.rag --config $(RAG_CONFIG) $(SEED_FLAGS)

.PHONY: trace-up
trace-up:
	docker compose up -d jaeger

.PHONY: nimbus-up
nimbus-up:
	uv run --locked uvicorn empath.apps.nimbusdesk.service:app --host 127.0.0.1 --port 8001

.PHONY: lock ensure-lock up down health logs restart seed test test-local seed-local clean
lock:
	docker build --target lock-export --output type=local,dest=. .

ensure-lock:
	@test -f uv.lock || $(MAKE) lock

up: ensure-lock
	docker compose build empath
	@if docker compose config --services | grep -qx embeddings; then docker compose build embeddings; fi
	docker compose up -d --wait --wait-timeout 900

health:
	docker compose exec -T empath python -m empath.deployment health

seed: ensure-lock
	docker compose build seed
	docker compose up -d --wait postgres
	@if docker compose config --services | grep -qx embeddings; then docker compose up -d --build --wait --wait-timeout 900 embeddings; fi
	docker compose run --rm seed

down:
	docker compose --profile test down

logs:
	docker compose logs -f

restart:
	docker compose restart empath nimbusdesk

test: ensure-lock
	docker compose --profile test build tests
	docker compose --profile test up -d --wait test-db
	docker compose --profile test run --rm tests

clean:
	@test "$(CONFIRM)" = "yes" || (echo 'Destroys this project volumes. Use make clean CONFIRM=yes'; exit 1)
	docker compose --profile test down --volumes --remove-orphans

.PHONY: embedding-check
embedding-check:
	docker compose exec -T embeddings python smoke.py

.PHONY: eval eval-plan
SPLIT ?= dev
REPEAT ?= 1
LIMIT ?=
CASE ?=
MODE ?= isolated
RESUME ?=
WORKERS ?=
STOP_AFTER_ERRORS ?= 3
eval-plan:
	python3 evaluation/run.py --config $(EVAL_CONFIG) --split $(SPLIT) --repeat $(REPEAT) $(if $(LIMIT),--limit $(LIMIT)) $(foreach c,$(CASE),--case $(c)) --mode $(MODE) $(if $(WORKERS),--workers $(WORKERS)) --stop-after-errors $(STOP_AFTER_ERRORS) --dry-run

eval:
	@test "$(CONFIRM_LIVE)" = "yes" || (echo 'Paid LLM calls: set CONFIRM_LIVE=yes'; exit 1)
	python3 evaluation/run.py --config $(EVAL_CONFIG) --split $(SPLIT) --repeat $(REPEAT) $(if $(LIMIT),--limit $(LIMIT)) $(foreach c,$(CASE),--case $(c)) --mode $(MODE) $(if $(WORKERS),--workers $(WORKERS)) --stop-after-errors $(STOP_AFTER_ERRORS) $(if $(RESUME),--resume $(RESUME)) --live

.PHONY: test-fast test-fast-local eval-smoke eval-full
# Offline tests of evaluation orchestration; no database or paid provider.
test-fast: ensure-lock
	docker compose --profile test build tests
	docker compose --profile test run --rm --no-deps tests pytest -q -p no:cacheprovider tests/test_acceleration.py tests/test_candidate.py tests/test_recovery.py

test-fast-local:
	python3 -m pytest -q tests/test_acceleration.py tests/test_candidate.py tests/test_recovery.py

eval-smoke:
	$(MAKE) eval CONFIG=$(EVAL_CONFIG) SPLIT=dev REPEAT=2 CASE='dev-12 dev-17' MODE=$(MODE) WORKERS=$(WORKERS) STOP_AFTER_ERRORS=$(STOP_AFTER_ERRORS) CONFIRM_LIVE=$(CONFIRM_LIVE)

eval-full:
	$(MAKE) eval CONFIG=$(EVAL_CONFIG) SPLIT=$(SPLIT) REPEAT=2 MODE=$(MODE) WORKERS=$(WORKERS) STOP_AFTER_ERRORS=$(STOP_AFTER_ERRORS) RESUME=$(RESUME) CONFIRM_LIVE=$(CONFIRM_LIVE)
