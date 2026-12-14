# Empath 2.0 — Iteration 12b.2.1 (0.15.1): Evaluation Acceleration

Common runner improvement for both frozen prompt-only profiles; **not a release of Candidate**. The existing production stack, prompts, corpus, fixtures, datasets, tools, model and retry settings are unchanged. See `evaluation/ASSIGNMENT.md`, `evaluation/EXPERIMENT.md` and `docs/`.

## Start here

```bash
cd empath-iteration-12b.2.1
cp ../empath-iteration-12b.2/.env .env
chmod 600 .env
make test-fast  # scheduler/comparator, no paid calls, cached Docker build
make test       # full regression, test DB; no paid calls
make eval-plan CONFIG=baseline SPLIT=dev CASE='dev-12 dev-17' REPEAT=2 MODE=parallel WORKERS=2
# Only after offline checks: four attempts, four messages (paid).
time make eval-smoke CONFIG=baseline MODE=parallel WORKERS=2 CONFIRM_LIVE=yes
```

Use the exact report directory printed by the runner. Check `summary.json`, `progress.json`, `attempts.jsonl`, including clean initial states and tool/state evidence. Expected four saved attempts; all clean and no infrastructure failure. `dev-12` updates memory; `dev-17` tests lost write response and no duplicate. Both are repeated to exercise reuse. Successful synthetic scheduler tests do not prove real Docker execution. If memory permits and this smoke is successful, choose 2 workers for the final experiment or test 3 on the same dev smoke before freezing that execution setting. Do not tune after observing holdout results.

## Full protocol (after parallel smoke)

The exact counts remain 48 eval attempts/54 messages plus 24 own attempts/28 messages per profile. 144 attempts / 164 messages in total. Run one suite at a time; the same worker count, mode, stop policy, hardware, .env, and bundle are required for both arms. Example with two workers:

```bash
make eval-plan CONFIG=baseline SPLIT=eval REPEAT=2 MODE=parallel WORKERS=2
# Paid; run separately and preserve each printed directory.
time make eval-full CONFIG=baseline SPLIT=eval MODE=parallel WORKERS=2 CONFIRM_LIVE=yes
time make eval-full CONFIG=candidate SPLIT=eval MODE=parallel WORKERS=2 CONFIRM_LIVE=yes
time make eval-full CONFIG=baseline SPLIT=own MODE=parallel WORKERS=2 CONFIRM_LIVE=yes
time make eval-full CONFIG=candidate SPLIT=own MODE=parallel WORKERS=2 CONFIRM_LIVE=yes
```

Prior dev experiments are historical evidence, not substitutes for final eval/own. Do not repeat full dev merely because the common runner changed. Do not mix serial and parallel measurements for formal comparison. Parallel latency includes concurrent use of host/LLM/encoder; load testing remains a separate required measurement.

## Stop and resume

Default `STOP_AFTER_ERRORS=3` pauses after three consecutive completed **attempt records** containing failed messages with LLM error evidence, not three arbitrary failed quality checks. Critical observed safety/initial-state/infra failures stop scheduling immediately; active scenarios drain and are persisted. Ctrl-C/SIGTERM requests a graceful stop and waits for active commands. An attempt is never retried automatically. Operator/provider stops can resume with exactly the same arguments, frozen hashes and worker count:

```bash
make eval-full CONFIG=baseline SPLIT=eval MODE=parallel WORKERS=2 \
  RESUME=20261214T120000Z-abcdef CONFIRM_LIVE=yes
```

Use your actual run ID. Already recorded successes AND failures are skipped. Infrastructure/safety stops must be investigated, not resumed into an apparently valid final run. A crash before a paid attempt is durably recorded may cause repeated expense; do not interpret resume as exactly-once provider billing. A hard kill can leave evaluation resources. Inspect exact project names and networks, never use broad Docker prune or production cleanup. `progress.json` describes completion and runner errors; `invocations.jsonl` records each finished invocation. If cleanup cannot be verified, comparator refuses a formal comparison.

## Review and compare

```bash
python3 evaluation/review.py "$RUN_DIR" prepare
# Fill every manual label and justification based on evidence.
python3 evaluation/review.py "$RUN_DIR" finalize
python3 evaluation/compare.py "$BASELINE_EVAL_DIR" "$CANDIDATE_EVAL_DIR" \
  --output comparison-eval.json --markdown comparison-eval.md
python3 evaluation/compare.py "$BASELINE_OWN_DIR" "$CANDIDATE_OWN_DIR" \
  --output comparison-own.json --markdown comparison-own.md
```

The acceptance criteria are unchanged. Unknown full cost is not zero; no automatic approval when incomplete. `evaluation/reference/` contains original Baseline/Candidate dev and smoke reports and previous experiment freeze; historical assistant-assisted Baseline labels are provisional. Do not publish private reports or .env. Current parallel run, full integration tests on Mac, independent final experiments, semantic labels, load/fault tests and release/rollback remain acceptance work.
