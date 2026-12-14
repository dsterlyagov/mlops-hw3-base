# Iteration 11 → 12a: changes and rationale

| File | Change | Rationale |
|---|---|---|
| Dockerfile | New base, lock-export, runtime, test, production stages | Shared image, explicit lock bootstrap, non-root runtime and isolated tests |
| .dockerignore | New exclusions for environment, caches and generated DB | Do not bake secrets or local state into images |
| compose.yml | Full four-service runtime plus one-shot seed and optional test profile | Health-ordered startup, internal DNS, persistent state, disposable integration DB |
| Makefile | lock/up/down/health/logs/restart/test/seed/clean; host variants retained | Unified lifecycle with explicit destructive confirmation |
| src/empath/deployment.py | Seed command, readiness and separate model metadata check | No paid health calls, fail closed on database/index or NimbusDesk failure |
| configs/nimbusdesk-local.yml | Independent OpenAI-compatible generation | External GPU or host LLM without changing app code |
| .env.example | Compose settings and explicit restricted corpus opt-in | Safe defaults and configurable deployment |
| src/empath/api.py, pyproject.toml | Version 0.13.0 | Release metadata; no business logic change |
| tests/test_deployment.py | Five tests | Check static Compose contract, readiness and model probe |
| README, CHANGELOG, docs | Updated and archived previous descriptions | Traceable deployment decisions |

Unchanged: agent, tools, memory, RAG, auth, journal, telemetry and NimbusDesk business logic. No added Python dependencies. Lock generation attempted, failed due PyPI timeout; no fabricated lock. Compose health/readiness uses one worker and does not assert live inference. Restricted docs require opt-in. Old volumes are not automatically migrated to explicit project name. See TESTING.md for actual checks.
