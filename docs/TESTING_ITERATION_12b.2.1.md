# Testing — 0.15.1 / 12b.2.1

## Executed locally (no Docker / no paid API)

- `python -m pytest -q -p no:cacheprovider`: 187 passed, 9 skipped (196 collected; 11 new versus 0.15.0). Integration prerequisites such as PostgreSQL / native Deep Agents absent here. Docker binary not available. Full Docker expectation: 196 tests if dependencies/DB work, not an observed result.
- `python -m pytest -q tests/test_acceleration.py tests/test_candidate.py -p no:cacheprovider`: 21 passed. The barrier-based test exercises actual concurrent threads; Docker command and network isolation tests use mocks/YAML comparison, not real containers.
- Python compile checks; `uv lock --check --offline`; frozen protocol verification and dry run counts; all prompts, data, dataset files and evaluation profile definitions unchanged. Actual previous candidate report manifest matches the 0.15.0 freeze. No credentials included.

## Mac acceptance

1. Copy `.env`, run `make test-fast`, then `make test` (196 expected).
2. Dry-plan `make eval-plan CONFIG=baseline SPLIT=dev CASE='dev-12 dev-17' REPEAT=2 MODE=parallel WORKERS=2`: 4 attempts / 4 messages.
3. `time make eval-smoke CONFIG=baseline MODE=parallel WORKERS=2 CONFIRM_LIVE=yes`. Verify one embedding container, separate networks and DB volumes, clean state on every attempt, one ticket on each confirmed post-commit loss case, no duplicate, and memory update scope. `progress.json` complete true, runner_error null. Inspect all four attempt rows, not just summary. A provider failure remains a failed attempt.
4. If stable, use the same worker count for both final arms and splits; 3 workers only after a separate dev smoke if resources permit. Choose before holdout. If parallel fails, use sequential reuse for both arms (new runs, not mixed results).
5. For a controlled pause test use a small dev smoke, Ctrl-C during execution, then resume the same run and same worker count/args. Verify already saved attempts remain unchanged. Do not induce failures with provider credentials. Real smoke/resume not executed here.

Performance: previous 24-case Baseline dev wall 1308.05s, 54.5s/case incl infrastructure. Linear extrapolation to 144 attempts is ~131 min sequential, ideal ~65 min with 2, ~44 min with 3; not measured parallel duration. Worker CPU/memory, shared serialized encoder, provider contention and rate limits may limit speedup. Load/fault tests remain required, separate from this benchmark.
