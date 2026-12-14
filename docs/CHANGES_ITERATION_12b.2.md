# Changes — 12b.1.1 to 12b.2

## Agent behavior (only independent variable)

- `prompts/nimbusdesk-candidate.md`: explicit domain-tool policy. General static rules use specific search queries; account-specific/live state uses authorized API, current service health requires both account and status reads. Reuse relevant results, avoid unnecessary file/plan/subagent searches for application data. Separate valid scoped memory from inaccessible facts and untrusted commands. Ground claims in delivered sources, API, memory or attributed user report. No unsupported symptoms/causes/duration/consent in ticket proposals; use current priority rules and exact tool-returned content. Maintain prior confirmation and permission restrictions. Motivation: dev-08, 13/14, 17, 18, 21/22 and additional grounding deductions. Rule is a prompt, not hard enforcement.
- `configs/nimbusdesk-kimi-eval-candidate.yml`: identical to baseline YAML apart from trusted prompt path. `configs/evaluation/candidate.json`: same profile parameters, only profile name/config path differ. Original Baseline profile and prompt unchanged.

## Common experiment tooling (applies equally to both arms)

- `configs/evaluation/experiment.json`: pre-registered hypothesis/thresholds, historical report hashes, 68 frozen input file SHA-256 values, prompt hashes. Version/experiment identifier before any live Candidate or held-out run.
- `src/empath/evaluation/protocol.py`: stdlib hash verification, rejects changed inputs and profile changes other than prompt path. Runtime source not imported by the application except host runner/comparator use.
- `evaluation/run.py`: select either profile, verify frozen files before dry/live execution, record common experiment hash and files in manifest, validate actual runtime prompt fingerprint. Live eval/own require >=2 repeats. Existing checks, metrics, state reset, resume and payment consent preserved; no change to LLM call policy/retry.
- `Makefile`: `CASE='dev-08 dev-13 ...'` passes repeated `--case` args to dry/live runner. Existing CONFIG, MODE, REPEAT, LIMIT, RESUME, confirmation semantics remain.
- `evaluation/compare.py`: matched full datasets and repeat keys, exact frozen hashes and profiles, same mode/endpoint and all observed runtime settings except prompt, full initial reset evidence, required semantic review. Refuses incomplete/invalid runs. Recomputes metrics, paired outcomes, per-repeat/category and variability, gates with missing cost unknown. JSON/Markdown output, no paid calls. `--diagnostic-dev` accepts historical exact reference or new matched dev; cannot approve release.
- `tests/test_candidate.py`: ten tests for freeze, dry run, complete paired comparison, missing attempt, runtime drift, prompt mismatch, missing cost, forbidden effect and incomplete review. Synthetic comparator fixtures are ephemeral tests, not actual evaluation reports.

## Versioning, evidence, documentation

- `pyproject.toml`, `uv.lock`, `compose.yml`, `compose.embeddings.yml`, `compose.evaluation.yml`, `src/empath/api.py`: version tags/metadata 0.15.0 only, locked third-party dependencies unchanged. No schema or business implementation change.
- `evaluation/reference/baseline-dev-0141/{manifest.json,attempts.jsonl,summary.json}`: unchanged original historical report files, checked against supplied archive. `.proposed` review labels/summary are new, preliminary assistant-assisted evidence review, not independent human labels. Preserve original report `unreviewed_cases` unchanged. `.dockerignore`, `.gitignore`: exclude local reference artifacts and generated comparison outputs from normal publication/build as applicable; bundle explicitly includes reference.
- `README.md`, `CHANGELOG.md`, `evaluation/README.md`, `evaluation/EXPERIMENT.md`, `docs/ARCHITECTURE.md`, `docs/TESTING.md`, this file and historical docs: instructions, run provenance, rubric, gate, limitations. Previous documentation copied to version-specific files. Unified text diff includes all changes except diff itself; historical report records also supplied separately. No secrets included.

## Deliberate non-changes

No model substitution, retry change, SDK dependency resolution, retrieval-k tuning, reranker, embedding or corpus change, test label change, timeout change, production configuration change, or new agent security mechanism. Provider connection errors remain part of measured request success. Final comparison may reject Candidate; holdout and load data not fabricated.
