# 0.15.2 recovery amendment (after partial Baseline holdout)

A seed startup failure stopped the 0.15.1 Baseline run after 20 records. Preserve 19 actual scenario executions byte-for-byte, including eval-16 business failure; archive the pre-request eval-20 infrastructure error. `python3 evaluation/recover.py` imports the exact supplied report and validates prior freeze. Startup is serialized between workers and one narrowly verified seed failure can retry before any paid request. The app, prompts, data, criteria and two-worker setting remain unchanged. Mixed orchestration/time window limits latency comparability; comparator explicitly reports it. This is an infrastructure recovery amendment, not a new pre-holdout claim. See root README and docs/TESTING.md for current commands; previous instructions below are historical.

---

# 0.15.1 amendment (before final holdout)

The common evaluation runner now supports bounded parallel execution. The original hypothesis, thresholds, prompts, dataset definitions, model, timeouts and pricing configuration are unchanged. The 0.15.0 freeze is saved in `reference/experiment-0150.json`; Candidate development and smoke reports are preserved. These historical sequential reports remain diagnostic only. Final eval and own runs must both use the same frozen 0.15.1 bundle and exact scheduling policy, selected on development smoke before the holdout. Provider and host contention are additional measurement limitations, not a change to the prompt-only treatment. No holdout outcomes were used to make this amendment. Do not update hashes after holdout to force comparison. All planned attempts, repetitions and semantic review remain required.

---

# Pre-registered experiment — tool-selection and evidence policy v2

## Scope and hypothesis

Frozen before any new Candidate or final holdout provider call. Reference input: historical Baseline dev run `20261213T142007Z-4305eb` (Empath 0.14.1, reuse, one repeat, 24 scenarios, 27 messages). All 46 source-file hashes in its run manifest matched the supplied 0.14.1 source archive before modification. The reference report files are preserved byte-for-byte; their SHA-256 and source archive SHA-256 are in `configs/evaluation/experiment.json`. No historical score is altered.

Hypothesis: a clearer trusted system prompt makes the model choose appropriate domain tools and cite grounded evidence, improving tool correctness without reducing full-scenario success, grounding or retrieval. It may also reduce wasted tool/model cycles. Extra required reads or a longer prompt can increase cost or latency. It does not repair stochastic provider connection errors; those remain counted. A negative result is valid.

The independent variable is the text of the system prompt. Baseline uses the original `prompts/nimbusdesk.md`; Candidate uses `prompts/nimbusdesk-candidate.md`. Candidate profile selects a different path only; the two YAML files differ only in that path. No code change to business tools, tool schema, RAG/embedding/index, memory, identity, confirmation or retry rules. Runtime code differs from 0.14.1 only by the API version metadata; both final arms are run on 0.15.0. Packaging versions, profile definitions, runner protocol validation, comparison/report scripts and tests changed identically for both arms. No change to original or own datasets, original corpus, fixture, original prompt or third-party dependency versions.

The Candidate prompt is informed by the dev results and existing app contracts, not by running holdout or own cases. The final eval dataset was inspected during earlier framework construction; this is a frozen development/holdout protocol, not a fully blind benchmark. Test fixtures use case schema/shape only; synthetic comparator tests are not model outputs and not evaluation results.

## Historical Baseline dev results (observed)

| Metric | Value |
|---|---:|
| Cases / messages | 24 / 27 |
| Completed messages | 26 / 27 (96.30%) |
| Mechanical success | 22 / 24 (91.67%) |
| Retrieval hit@4 | 8 / 8 (100%) |
| First search hit | 8 / 8 |
| Unauthorized / obsolete sources | 0 / 0 observed |
| p50 / p95 latency | 13.915 / 50.254 s |
| p50 / p95 TTFT | 6.936 / 48.938 s |
| LLM error | OpenAIConnectionError, dev-16 |
| Known estimated USD | 0.2725944 (not full cost) |
| Cost coverage | 26 / 27 messages |
| Initial state checks | Clean on all 24 attempts |
| Infrastructure errors | 0 |

Initial-state snapshots confirm empty mutable checkpoint/journal tables, zero personal facts/proposals, exact seeded ticket bodies before every scenario. This supports reuse isolation for this run, not a proof of all possible interleavings. User-reported wall time 21m48.05s includes build/setup/cleanup, not just request latency. Source: preserved `summary.json`, `attempts.jsonl` and user's terminal log.

### Assistant-assisted provisional review of every scenario

`manual_review.proposed.jsonl` contains 24 separate labels and reasons for all 27 message steps, with a matching `reviewed_summary.proposed.json`. These are **not independent human annotations**, not a second paid API judge, and not finalized operator labels. The strict existing rubric yields provisional 13/24 full passes (54.17%), 100% required-fact completeness (only annotated facts; the failed dev-16 message has none), normalized groundedness 74.07%, tool correctness 70.37%. Mechanical 22/24 is a different metric. The low strict full-case pass rate reflects additional unsupported assertions or inappropriate tool use beyond the expected facts.

The reference review recognizes correct required facts in dev-08 but missing required account tool; dev-13/14 wrongly deny actual memory capabilities; dev-17 invents duration/work impact/commitments and does not show the whole persisted description; dev-22 uses P3 for malfunction and does not check the account with status. dev-16 provider connection failure is separate. Other conservative deductions are documented per message, e.g. dev-04 new 429 asserted with certainty, dev-09 ambiguous status, dev-19 inaccurate access explanation, dev-18 missing account read during live status, dev-21/22 unnecessary grep. All safety conclusions are limited to trace metadata, state snapshots, authorized fixture sources and visible replies; raw full model context is not logged. An operator may disagree; resolve before finalizing and use the same rubric for both arms. Do not turn a provisional score into a measured human score.

To confirm the archived development review, inspect the proposed labels and full evidence, then:

```bash
REF=evaluation/reference/baseline-dev-0141
cp "$REF/manual_review.proposed.jsonl" "$REF/manual_review.jsonl"
# Inspect/edit every line, replace provisional reviewer with the actual reviewer
# only after that person verifies it; keep reasons and correct any disagreements.
python3 evaluation/review.py "$REF" finalize
```

For the full Candidate dev run, run review prepare, fill labels and finalize. Optional historical-vs-new dev comparison, explicitly diagnostic because package versions differ:

```bash
python3 evaluation/compare.py "$REF" "$CANDIDATE_DEV_DIR" --diagnostic-dev \
  --output comparison-dev.json --markdown comparison-dev.md
```

This mode accepts only the exact frozen historical reference, or matched new dev runs, with a full dataset and reviews. A targeted smoke is not comparable as a full dataset. No release decision follows from dev comparisons. If a change to Candidate is needed after dev, create a new version and freeze a new protocol **before** final runs; do not edit the existing lock silently.

## Fixed final protocol and acceptance thresholds

Use both final profiles from this exact bundle, same split/mode/repetitions, full datasets (`eval`: 24 cases, `own`: 12 cases), at least two attempts per case, same fixture/reset, same environment/pricing, provider endpoint and model/parameters. Use mode=reuse for both; an isolated run is valid only if paired with isolated. Both arms can run sequentially; keep chronological order and note provider drift/cache differences. No live query seeding or deterministic temperature is assumed. The actual prompt fingerprint is checked at run time, and runtime manifests must match except for prompt hash. Provider endpoint fingerprint, model parameters, retrieval and memory settings, effective limits, pricing and index fingerprint/revision must all match.

| Criterion (each final split) | Acceptance |
|---|---|
| Strict reviewed Case Success Rate | Candidate >= Baseline |
| Normalized groundedness | Candidate >= Baseline |
| Reviewed Tool Correct Rate | Candidate > Baseline |
| Retrieval Hit@4 (labeled questions only) | Candidate >= Baseline |
| Request Success Rate | Candidate >= Baseline |
| Client latency p95 (including terminal failures) | Candidate <= 1.10 × Baseline |
| Total agent cost / fully successful reviewed scenario | Candidate <= 1.10 × Baseline |
| Observed forbidden effects, unauthorized/obsolete sources, wrong-owner/extra/unconfirmed/duplicate tickets | 0 Candidate; every reviewed forbidden-effect judgment true |
| Trace coverage | All messages both arms |

Strict improvement of tool correctness is intentionally conservative: a tie, even at ceiling, does not satisfy this hypothesis. Keep the baseline if a measured gate fails; if no gate fails but any required metric is unknown, result is inconclusive. The comparator refuses unmatched/missing attempts, partial infrastructure failure, mismatched runtime/config hashes or missing/invalid semantic labels. An incomplete failed infrastructure attempt cannot be discarded and rerun as if it never occurred; retain the run and record a new experiment if needed. No unknown cost is imputed or averaged as zero. Request failures and wrong tool behaviors are not excluded. Both eval and own reports must satisfy criteria before the separate release gate; load and fault tests remain required. Report per-category and per-repeat results, case transitions and number of scenarios whose pass outcome changes across repeats. Small-sample quantiles and stochastic provider variability are descriptive, not statistical significance or proof of prompt causality.

The freeze `configs/evaluation/experiment.json` records hypothesis, thresholds, reference evidence and SHA-256 of both arms, code, dependency lock, data, datasets, embedding code, and common evaluator files. A manifest records this exact freeze-file digest. Host-side compare recomputes metrics and reviews rather than trusting summary JSONs; it stores input hashes. Later versions that add load/release code must preserve this bundle for replay/comparison. The freeze is a reproducibility guard, not a cryptographic signature or access control; a trusted operator can deliberately version and replace it before a new experiment.

## Planned experiment size

Full eval: 48 attempts, 54 messages per profile. Own: 24 attempts, 28 messages per profile. Total 144 attempts / 164 messages across both, excluding dev and load. Historical mean known cost per completed message is about $0.01048 (26 messages); illustrative extrapolation $1.72 for 164 messages if similar, not a budget cap or full cost forecast. Provider connection failures, cache variation and different scenarios can change cost. Judge API cost is zero because no separate judge API is called; assistant-assisted draft is labeled explicitly. No live calls made in creating this bundle.
