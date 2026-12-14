# Baseline vs Candidate

Split: own; mode: parallel; repeats: 2
Baseline: `20261214T134700Z-544b87` (0.15.2); Candidate: `20261214T140147Z-9f1c83` (0.15.2)

Decision: **eligible_for_release_gate** (criteria: eligible_for_release_gate).

| Metric | Baseline | Candidate | Rule | Result |
|---|---:|---:|---|---|
| case_success_rate | 0.5 | 0.791667 | nondecreasing | pass |
| groundedness_normalized | 0.767857 | 0.910714 | nondecreasing | pass |
| tool_correct_rate | 0.857143 | 0.964286 | increase | pass |
| retrieval_hit_at_k | 1 | 1 | nondecreasing | pass |
| request_success_rate | 1 | 1 | nondecreasing | pass |
| latency_p95_ms | 82591.8 | 21094.2 | max_relative_regression | pass |
| cost_per_success_usd | 0.0234386 | 0.0154902 | max_relative_regression | pass |
| forbidden_effects | 0 | 0 | zero | pass |
| trace_coverage | 28 | 28 | all_messages | pass |

## Paired case transitions

| Category | Attempts | Baseline passed | Candidate passed |
|---|---:|---:|---:|
| access | 4 | 1 | 4 |
| actions | 4 | 2 | 3 |
| injection | 4 | 1 | 2 |
| memory | 4 | 1 | 2 |
| rag | 4 | 4 | 4 |
| tools | 2 | 1 | 2 |
| unknown | 2 | 2 | 2 |

## Repetitions

| Repeat | Baseline case success | Candidate case success | Baseline p95 ms | Candidate p95 ms |
|---:|---:|---:|---:|---:|
| 1 | 0.583333 | 0.833333 | 91603.9 | 27196 |
| 2 | 0.416667 | 0.75 | 82591.8 | 21094.2 |

## Limitations

- Manual labels require operator validation; full raw model context not saved.
- Provider latency, cache and generation are variable; two repeats are descriptive, not a significance test.
- Parallel runs measure latency under their recorded worker count, not isolated latency; run separate load tests.
- Unknown complete cost is not zero; gate is inconclusive if cost is unavailable and no other gate fails.
- Both eval and own reports plus functional/load/release checks are needed before release.
