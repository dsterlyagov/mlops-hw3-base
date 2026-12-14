# Acceptance — 0.15.0 / 12b.2

## Actual authoring checks (not Docker)

- Original 0.14.1 regression set in this environment: `python -m pytest -q -p no:cacheprovider` -> **166 passed, 9 skipped**, 2.96 s. New bundle: `pytest -q -p no:cacheprovider` -> **176 passed, 9 skipped**, 5.12 s. Total 185 tests, 10 new. The skipped tests require integration dependencies (native Deep Agents and/or PostgreSQL) missing in the authoring environment. Docker is unavailable here. Full Docker target **185 tests** if all prerequisites are available, not an observed result.
- `uv lock --check --offline` -> CPython 3.13.5, 98 packages resolved, success; root version updated, third-party lock unchanged.
- `make eval-plan CONFIG=candidate SPLIT=dev CASE='dev-08 dev-13 dev-14 dev-17 dev-22' MODE=reuse` -> 5 attempts, 6 messages, no paid calls. Baseline eval plan -> 48/54; Candidate own plan -> 24/28.
- Historical 0.14.1 manifest: all 46 hashes matched original extracted 0.14.1 source before modifications. Historical report source files byte-identical to archive. Strict rubric applied as proposed review; no overwrite of summary. Diagnostic historical load validated using temporary copy with proposed labels, formal mode rejects that version. No full diagnostic comparison possible until actual Candidate dev run.
- Comparator unit tests are synthetic and disposable: happy path, incomplete/mismatched attempt, wrong prompt/runtime, unknown cost, forbidden effects, incomplete review. No fabricated real attempts/results. First pytest CLI import failed because project root was absent from sys.path; fixed test import and reran exact CLI successfully.

## Mac acceptance

1. Copy `.env` locally, chmod 600; `make test`. Retain previous real working stack; don't run destructive cleanup on it.
2. Targeted Candidate dev smoke in reuse mode (five cases/six messages, explicit paid confirmation). Review response, current source and tools, state and diagnostics; exact command in README. Confirm runtime prompt hash matches Candidate. A one-off provider connection failure must remain in records; do not mask it as success.
3. If suitable, run complete Candidate dev, fill review, optionally compare with historical Baseline dev (`--diagnostic-dev`). Operator verifies 24 proposed Baseline labels and uses same rubric. If prompt needs further adjustment, create a new frozen version before holdout; don't tune after holdout.
4. After accepting frozen Candidate and criteria, run both full eval and own splits twice, same runtime/limits/reuse; record explicit run dirs, fill semantic review for all, compare JSON/Markdown. Inspect quality/cost/latency and safety gates. Both final splits must pass to be eligible for release gate; an inconclusive/failed Candidate is legitimate.
5. Load test chosen version, controlled fault tests, release checks and rollback remain separate next iterations. No claimed Candidate improvement or release.

## Acceptance evidence from user's 0.14.1 runs

Isolated dev-01 succeeded (14.80 s, TTFT 11.79 s). Reuse repeated dev-01 twice successfully (8.80/12.13 s, cost complete $0.0209634 total). Full dev run 24 attempts, 27 messages, 26 completed, 22 mechanical passes, zero infrastructure failures, BGE-M3 reuse and clean mutable initial-state checks. Full case success and quality labels are separate from mechanical. See frozen historical reference and EXPERIMENT.md. 0.14.1 complete Docker test count and real resume still not supplied; current 0.15.0 full Docker acceptance is outstanding.
