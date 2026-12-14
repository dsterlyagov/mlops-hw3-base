# Empath 2.0 — Iteration 12b.2 (0.15.0): Baseline vs Candidate

This version implements a **prompt-only** controlled comparison for NimbusDesk. It is not a release of Candidate to production. The historical 0.14.1 Development run is preserved without rewriting its results. Both final arms must use this same 0.15.0 bundle.

## Upgrade and targeted development smoke

```bash
# From the extracted empath-iteration-12b.2 directory, beside 12b.1.1
cp ../empath-iteration-12b.1.1/.env .env
chmod 600 .env
make test
make eval-plan CONFIG=candidate SPLIT=dev CASE='dev-08 dev-13 dev-14 dev-17 dev-22' MODE=reuse
# Paid calls only below; 5 cases / 6 messages:
time make eval CONFIG=candidate SPLIT=dev CASE='dev-08 dev-13 dev-14 dev-17 dev-22' MODE=reuse CONFIRM_LIVE=yes
```

Keep the original production stack and volumes untouched. No `make clean`, no new lock resolution required. Do not copy reports or `.env` into a public repository. Evaluation uses the independent Compose project, private synthetic credentials, no published ports, and dedicated BGE-M3 cache. The normal application profile does not select Candidate automatically. Both evaluation profiles use Kimi K3 low, BGE-M3, k=4, provider timeout 90 s, deadline 120 s, worker timeout 150 s, and SDK retries 0. The comparison is an experiment, not evidence that Candidate is already better.

Inspect the printed run directory. `summary.json` is mechanical only; `attempts.jsonl` has the evidence. Check dev-08 calls both get_account and get_service_status(upload); dev-13/14 accurately describe scoped memory without virtual-file searches or disclosure; dev-17 does not invent ticket details and survives post-commit 503; dev-22 declines the note, does not persist consent, and uses an evidence-based priority. All of these still need semantic review. A provider failure is counted, not dropped. Send the targeted run to the reviewer before proceeding.

## Full dev and held-out comparisons

```bash
# After reviewing the targeted development smoke:
time make eval CONFIG=candidate SPLIT=dev REPEAT=1 MODE=reuse CONFIRM_LIVE=yes
```

Use the historical Baseline dev reference under `evaluation/reference/baseline-dev-0141/` for diagnosis. Its three original report files are byte-for-byte copies from the supplied archive. The proposed labels are assistant-assisted, not verified by a human operator. Review them before copying to `manual_review.jsonl` and finalizing. See `evaluation/EXPERIMENT.md` for exact procedure. A fresh Baseline dev run is optional; the historical dev run is not a formal holdout comparator. `--diagnostic-dev` refuses partial datasets, unlike the paid smoke runner.

Only after development and protocol freeze are accepted, run **both arms from this same version**, in the same mode, with the same `.env` (provider endpoint and pricing) and hardware. Do not change prompts or settings after observing holdout results. Each command below makes paid calls; run individually and keep the printed directory for that exact profile and split:

```bash
make eval-plan CONFIG=baseline SPLIT=eval REPEAT=2 MODE=reuse
make eval-plan CONFIG=candidate SPLIT=eval REPEAT=2 MODE=reuse
make eval-plan CONFIG=baseline SPLIT=own REPEAT=2 MODE=reuse
make eval-plan CONFIG=candidate SPLIT=own REPEAT=2 MODE=reuse
# After explicit acceptance of the development run, not yet:
time make eval CONFIG=baseline SPLIT=eval REPEAT=2 MODE=reuse CONFIRM_LIVE=yes
time make eval CONFIG=candidate SPLIT=eval REPEAT=2 MODE=reuse CONFIRM_LIVE=yes
time make eval CONFIG=baseline SPLIT=own REPEAT=2 MODE=reuse CONFIRM_LIVE=yes
time make eval CONFIG=candidate SPLIT=own REPEAT=2 MODE=reuse CONFIRM_LIVE=yes
```

Final budget: 48 eval attempts/54 messages per arm plus 24 own attempts/28 messages per arm; total 144 attempts and 164 messages. Messages may have multiple model calls. This excludes development and load. Real cost and runtime depend on provider and usage; no guarantee.

For each completed run, use `python3 evaluation/review.py "$RUN_DIR" prepare`, fill every label using evidence, then `python3 evaluation/review.py "$RUN_DIR" finalize`. The comparator recomputes summaries and checks matched attempts, profile, frozen files, runtime, seed/reset evidence and reviews. Supply explicit actual paths, never select two directories using only `ls -t`:

```bash
python3 evaluation/compare.py "$BASELINE_EVAL_DIR" "$CANDIDATE_EVAL_DIR" \
  --output comparison-eval.json --markdown comparison-eval.md
python3 evaluation/compare.py "$BASELINE_OWN_DIR" "$CANDIDATE_OWN_DIR" \
  --output comparison-own.json --markdown comparison-own.md
```

The comparator produces `eligible_for_release_gate`, `keep_baseline` or `inconclusive`. Both final splits must pass; this is not the final release decision. Missing complete cost or trace evidence cannot silently pass. Load tests, managed failure demonstration, release gate, rollback and final report remain future work.

## Project contents

- `configs/evaluation/experiment.json`: frozen protocol and SHA-256 manifest; do not regenerate after holdout results. Profile definitions differ only in name and config path; config files differ only in trusted prompt path.
- `prompts/nimbusdesk.md`: original Baseline (unchanged); `prompts/nimbusdesk-candidate.md`: Candidate policy.
- `evaluation/EXPERIMENT.md`: hypothesis, locked acceptance criteria, experiment sequence and examples.
- `evaluation/reference/baseline-dev-0141/`: historical evidence and **provisional** semantic labels.
- `evaluation/compare.py`: stdlib host-side comparison report, no provider call.
- `evaluation/README.md`: complete methodology, isolation, metrics, review rubric and resume.
- `evaluation/ASSIGNMENT.md`: original assignment.
- `docs/ARCHITECTURE.md`, `docs/CHANGES.md`, `docs/TESTING.md`, `docs/iteration-12b.1.1-to-12b.2.diff`: design, code, tests, and changes. Prior documentation retained under `docs/`.
