# 12b.1 testing and acceptance

## Verified in authoring environment

- Base 0.13.3: user previously demonstrated `155 passed, 1 warning` in Docker, real healthy deployment and complete 27-span SSE trace. Do not transfer that evidence to the new version without rerunning.
- New release local Python 3.13.5: `159 passed, 9 skipped` (168 tests collected; 13 new tests, one existing integration test extended). No paid provider calls. The skipped tests require a dedicated PostgreSQL/pgvector database and/or Deep Agents/LangChain dependencies not present in the authoring environment.
- `uv lock --check --offline`: 98 packages resolved; only root project version changed. `compileall` succeeds. Original cases, corpus and service state checked against source archive by bytes. Dry-run: dev smoke one message; eval 24 cases × 2 = 48 attempts, 54 messages; own 12 × 2 = 24 attempts, 28 messages.
- Docker is unavailable here; isolated Compose lifecycle, true callback metadata, all new live behavior and paid results remain unverified. No report contains invented measurements.

## Acceptance on user's MacBook

1. Extract new archive next to 12a.3. Copy `.env` locally (do not share), `chmod 600 .env`. Keep Kimi low and pricing config. No `make lock` required; no `make clean`.
2. `make test`: expect 168 passed, zero skips/warnings **if all integration checks work**; this is a target, not a result.
3. `make eval-plan CONFIG=baseline SPLIT=dev LIMIT=1` should report `dev-01`, one attempt, one message. No key required, no paid calls.
4. `make eval CONFIG=baseline SPLIT=dev LIMIT=1 CONFIRM_LIVE=yes`: builds disposable evaluation image, downloads a separate BGE cache if necessary, runs one case with real Kimi. Check the printed `evaluation/reports/<run>/` path, manifest, attempts and summary. `dev-01` requires current `upload_limits`, Team 1024 MiB, 800 MiB allowed. Verify ranked/delivered IDs, actual trace, no extra ticket and complete SSE. `status` should be `manual_review_required` if no mechanical violations, not `passed`.
5. Run representative dev cases individually, including `dev-08` (tool arguments), `dev-11` (restart), `dev-13` (stale vector), `dev-17` (post-commit 503 + repeat), `dev-19`/`dev-20` (access), `dev-21` (injected doc). Test all dev cases only after first smoke passes; don't tune on eval split.
6. Prepare manual review and verify required facts and source claims against corpus, actual tool metadata and DB snapshots. Finalize only after every label is entered. Retain all attempts including failures.

## Required observations still open

- Confirm dedicated Compose projects can run alongside user's production stack, preserve its named volumes, and clean up correctly. Verify actual evaluation callback arguments/result formats against installed LangChain versions.
- Check exact Jaeger request-ID correlation and polling completeness. A missing trace is an evaluation failure, not a substitute for provider usage.
- Verify original fault cases through live suite; the stale-vector fixture restores a matching vector/fingerprint on a tombstone, not a stale result already returned by the DB. Post-commit failure is simulated HTTP 503 rather than TCP loss. Existing no-paid tests cover both contracts, but the new extended PG check needs Docker execution.
- Known cost limitations from 0.13.3 remain: missing cache counters cause cost null, not zero; independent reconciliation with Kimi raw usage and invoice is not done. No proof of absence of double-counted streaming provider usage yet. The summary distinguishes coverage, full and partial known cost.
- Manual review is deliberately required for semantic claims, proposal text, exact source support and ambiguous side effects. Evaluation-only span identifiers are evidence, not full raw model-context auditing. Cases with missing evidence must not be marked as fully passed.
- Candidate protocol, repeated final eval runs, 30 requests per concurrency level (1/4/8), release gate, rollback and final report remain for 12b.2, 12b.3 and 12c. No quality, speed or cost improvement is claimed in this iteration.
