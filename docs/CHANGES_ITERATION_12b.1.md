# 12b.1 — Changes relative to the accepted 0.13.3 archive

| File | Change and rationale |
|---|---|
| `evaluation/datasets/cases_dev.jsonl` | Exact copy of assignment's 24 development cases; no rewrites. |
| `evaluation/datasets/cases_eval.jsonl` | Exact copy of assignment's 24 final cases; no rewrites. Keep tuning on dev, not eval. |
| `evaluation/datasets/cases_own.jsonl` | 12 original scenarios with `detects` rationale: 2 access, 2 memory, 2 fault/retry, 2 injected document, 4 other. |
| `evaluation/datasets/tool_arguments.json` | Explicit expected arguments for six existing/own cases with known required ticket/service calls. Kept separately from official JSONL. |
| `evaluation/ASSIGNMENT.md`, `evaluation/REPORT_TEMPLATE.md` | Exact assignment/reference report copied for reproducibility. |
| `configs/evaluation/baseline.json` | Baseline definition: existing Kimi/local embedding profile, default budgets, restricted synthetic documents enabled and SSE protocol. No candidate tuning. |
| `compose.evaluation.yml` | Standalone, explicit evaluation project; no published ports, private DB/SQLite/Jaeger, random identity tokens supplied by host, external evaluation-only weights cache. Fault flag set per case. |
| `evaluation/run.py` | Host orchestration, dry-run, explicit paid opt-in, per-case fresh project and repeated attempts, restart, exact DB snapshots, mechanical checks and JSONL result storage. Reuses one built evaluation image; isolated state each attempt. Stops on infrastructure/cleanup error. |
| `src/empath/evaluation/worker.py` | Executes public APIs with identity/session mapping; SSE TTFT from first nonblank delta, request ID matching; waits for exact Jaeger trace; authorized memory CRUD, capture/confirm/replay, safe test-only stale-vector fault. Records resolved runtime profile. |
| `src/empath/evaluation/evidence.py` | Allowlisted tool identifiers, limited parsing for LangChain tool arguments/result, domain-error detection for evaluation. |
| `src/empath/evaluation/metrics.py` | Retrieval evidence from actual ranked/delivered chunks, source currency/access checks, missing required tools, token/cost coverage, nearest-rank latency and TTFT percentiles. Does not use text substring matches as semantic correctness. |
| `evaluation/review.py` | Creates blank per-attempt manual review template; validates complete labels/reasons; aggregates factual completeness, grounding, tool/case correctness and cost per success; never auto-passes unreviewed output. |
| `src/empath/rag.py` | Evaluation-only ranked-source span metadata before context trimming; normal SQL/search behavior unchanged. |
| `src/empath/observability.py` | Evaluation-only delivered sources, memory IDs, safe tool arguments/results. Existing cost formulas and production privacy defaults unchanged. |
| `src/empath/reliability.py` | Pass callback input only to evaluation allowlist parser; capture business error result in evaluation mode (not raw output). Budget behavior unchanged. |
| `src/empath/jaeger.py` | Export allowlisted evaluation metadata and integer start time for ordering retrievals. Existing request correlation remains usable. |
| `src/empath/api.py` | Correct stale FastAPI version to 0.14.0; no endpoint contract change. |
| `tests/test_evaluation.py` | 13 new offline tests: dataset distribution, Compose isolation, evaluation guard, SSE success/error, partial usage, source evidence, redaction, manual labels, metric denominator, missing retrieval metadata and action invariants. |
| `tests/test_longterm.py` | Existing pgvector integration test additionally restores a stale vector with matching fingerprint into a tombstone, checks search exclusion. No paid calls. |
| `Dockerfile` | Copy eval inputs/Compose into test stage so offline tests run inside Docker; runtime already packages worker modules via src/. |
| `pyproject.toml`, `uv.lock` | Project version 0.14.0. All external packages unchanged; lock validated offline. Removed `cache_dir` because test image explicitly disables cacheprovider, avoiding the user's warning. |
| `compose.yml`, `compose.embeddings.yml` | Image tags 0.14.0; ordinary service topology, volumes, ports unchanged. |
| `Makefile` | `make eval-plan` and guarded `make eval CONFIG=baseline SPLIT=dev LIMIT=1 CONFIRM_LIVE=yes`. Default remains dev for tuning. Eval split requires at least two repeats. |
| `.gitignore`, `.dockerignore` | Exclude generated evaluation reports (potentially containing synthetic data) from source control and build context. |
| `README.md`, `CHANGELOG.md`, `docs/*`, `evaluation/README.md` | Installation, protocol, schema/metrics, limitations, acceptance plan, prior docs preserved. |

No new dependencies, LLM provider changes, SQL schema migration, changes to `prompts/nimbusdesk.md`, or replacement of native Deep Agents. The complete diff is stored alongside the historical documentation.
