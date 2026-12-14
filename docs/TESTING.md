# RC1 supplement

See [SUBMISSION_RC1.md](SUBMISSION_RC1.md) and [RUN_TESTS.md](../RUN_TESTS.md). Frozen application and evaluation unchanged.

# Testing — 0.15.2

Local regression: 200 passed, 9 skipped (209 collected), no Docker binary or real Kimi calls. Fast suite: acceleration, candidate and recovery tests. Actual supplied 0.15.1 report imported offline; 19 rows retained byte-for-byte, one setup failure archived, 29 missing keys verified with mocked orchestration. Tests reject tampered source and retained prefix, repeat migration into existing run, retry of ambiguous/post-request/cleanup failures; verify one retry only and safe seed diagnostic extraction. No live seed retry or Docker resume measured. `uv lock --check --offline` passed.

Mac acceptance:
1. Copy `.env` from 0.15.1, run `make test-fast`, optionally full `make test` (209 expected if integration prerequisites available).
2. `python3 evaluation/recover.py` (offline, exact supplied report bundled). Inspect summary (19 cases, 20 messages, 1 mechanical failure, known cost 0.1745766 USD), progress and original archive. Do not delete the original checkout or report.
3. Resume `make eval-full CONFIG=baseline SPLIT=eval MODE=parallel WORKERS=2 RESUME=20261214T120447Z-cac00a CONFIRM_LIVE=yes`. Expected 29 new attempts only; 48 final canonical records, original evidence remains. Actual provider/safety outcomes are not guaranteed. No new holdout tuning.
4. If seed fails once, verify the separate infrastructure JSONL; if failure persists or isolation fails, stop and send report, no manual bypass.
5. After complete baseline, run Candidate and own under the same 0.15.2 worker settings; disclose mixed scheduling in comparator. Final semantic review, load testing and release remain pending.
