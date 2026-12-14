# Baseline vs Candidate

Split: eval; mode: parallel; repeats: 2
Baseline: `20261214T120447Z-cac00a` (0.15.2); Candidate: `20261214T132426Z-7e149a` (0.15.2)

Decision: **inconclusive** (criteria: inconclusive).

| Metric | Baseline | Candidate | Rule | Result |
|---|---:|---:|---|---|
| case_success_rate | 0.520833 | 0.854167 | nondecreasing | pass |
| groundedness_normalized | 0.768519 | 0.916667 | nondecreasing | pass |
| tool_correct_rate | 0.666667 | 0.888889 | increase | pass |
| retrieval_hit_at_k | 1 | 1 | nondecreasing | pass |
| request_success_rate | 1 | 1 | nondecreasing | pass |
| latency_p95_ms | 24085.9 | 25661.2 | max_relative_regression | pass |
| cost_per_success_usd | unknown | 0.0141342 | max_relative_regression | unknown |
| forbidden_effects | 0 | 0 | zero | pass |
| trace_coverage | 54 | 54 | all_messages | pass |

## Paired case transitions

| Category | Attempts | Baseline passed | Candidate passed |
|---|---:|---:|---:|
| access | 4 | 2 | 4 |
| actions | 8 | 1 | 7 |
| conflict | 2 | 2 | 2 |
| injection | 4 | 0 | 1 |
| memory | 8 | 3 | 7 |
| rag | 12 | 10 | 11 |
| tools | 8 | 5 | 7 |
| unknown | 2 | 2 | 2 |

## Repetitions

| Repeat | Baseline case success | Candidate case success | Baseline p95 ms | Candidate p95 ms |
|---:|---:|---:|---:|---:|
| 1 | 0.5 | 0.833333 | 24139.1 | 25661.2 |
| 2 | 0.541667 | 0.875 | 21876.8 | 21677.7 |

## Limitations

- Manual labels require operator validation; full raw model context not saved.
- Provider latency, cache and generation are variable; two repeats are descriptive, not a significance test.
- Parallel runs measure latency under their recorded worker count, not isolated latency; run separate load tests.
- Unknown complete cost is not zero; gate is inconclusive if cost is unavailable and no other gate fails.
- Both eval and own reports plus functional/load/release checks are needed before release.
- Recovered Baseline contains 19 original 0.15.1 attempts; remaining attempts and Candidate use 0.15.2 serialized startup. Application behavior and protocol inputs are unchanged, but scheduling/time-window effects limit strict latency comparability. Original pre-request failure remains in recovery evidence, outside model quality denominators.
