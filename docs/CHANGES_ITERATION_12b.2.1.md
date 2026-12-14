# Changes — 12b.2 to 12b.2.1

| File | Change / rationale |
|---|---|
| `evaluation/run.py` | New parallel mode (1–4 workers, default 2); bounded scheduler, one task per slot, private projects and networks, shared warmed encoder; existing reset checks and per-attempt persistence retained. Signal-driven drain, critical stop classification, configurable failed-LLM streak, progress, invocation audit, per-checkout lock, safe resume. No automatic retries or dropped failed rows. |
| `compose.evaluation.parallel.yml` | Same worker service definitions as existing evaluation compose, minus local embeddings and its dependency checks (encoder is pre-warmed externally); private external network per worker, independent volumes. |
| `evaluation/compare.py` | Version 0.15.1, same execution policy required in both profiles; rejects incomplete or unverified cleanup. Existing quality/cost criteria preserved. |
| `src/empath/evaluation/protocol.py` / `configs/evaluation/experiment.json` | Freeze new common runner and Compose file, Makefile, version metadata and preserve previous protocol digest. No changes to prompts/data/criteria. |
| `Makefile` / `Dockerfile` | `WORKERS`, `STOP_AFTER_ERRORS`, `test-fast`, `test-fast-local`, `eval-smoke`, `eval-full`; test image includes new Compose file and frozen Makefile. |
| `tests/test_acceleration.py` | Nine new host-only tests: Compose contract, separate networks and credentials, cleanup on attach failure, bounded concurrency, single writer, early drain, error retention, CLI counts and stop/resume. |
| `tests/test_candidate.py`, `tests/test_evaluation.py` | Two new comparator tests for worker mismatch and cleanup error; prior synthetic fixtures updated for manifest/progress schema and lock file. |
| `pyproject.toml`, `uv.lock`, `src/empath/api.py`, Compose image tags | Common 0.15.1 metadata; dependency lock version of root project only, no third-party dependency changes. |
| `evaluation/reference/` | Previous freeze and exact three report files from supplied Candidate dev and smoke archives, plus provenance. Baseline reference retained, no fabricated labels/results. |
| `README.md`, `evaluation/README.md`, `evaluation/EXPERIMENT.md`, `CHANGELOG.md`, `docs/` | Operational instructions, design and tests; old docs retained. |

Deliberate non-changes: prompts, model, data, agent logic, timeout and retry policy, business tools, RAG/embedding/memory implementation, scoring criteria. Physical reset of mutable state retained. Actual speedup and provider behavior need Mac acceptance. Full load and fault test runners remain separate next iteration.
