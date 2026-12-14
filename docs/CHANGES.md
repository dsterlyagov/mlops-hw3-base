# RC1 supplement

See [SUBMISSION_RC1.md](SUBMISSION_RC1.md) and [RUN_TESTS.md](../RUN_TESTS.md). Frozen application and evaluation unchanged.

# Changes — 12b.2.1 → 12b.2.2 (0.15.2)

| File | Modification and reason |
|---|---|
| `evaluation/run.py` | Shared startup mutex across parallel workers (entire Compose startup, including seed/readiness; model calls still concurrent). Explicit failure phase. On positively identified seed exit 1 before Empath starts, with successful cleanup, persist failed setup then retry once. All other infrastructure/quality/safety failures retain existing policy. Extract only the class from the existing bounded deployment diagnostic line. Validate migrated evidence on resume. |
| `evaluation/recover.py` | Offline one-time import of the exact supplied 0.15.1 partial report, checked by SHA-256 against bundled original evidence and the frozen old protocol. Preserve 19 records byte-for-byte, archive the 20th pre-request seed failure, recompute summary, build new 0.15.2 manifest and retain original manifest and invocation history. Refuse overwrite or safety/ambiguous failures. Revalidate unchanged retained prefix on resume and comparison. |
| `evaluation/compare.py` | Accept new frozen version; verify recovery provenance; disclose mixed runner timing and recovered infrastructure failure separately from model-quality scores. No scoring criteria changed. |
| `evaluation/reference/` | Exact source report files and 0.15.1 experiment freeze (synthetic evaluation data; do not publish indiscriminately). |
| `configs/evaluation/experiment.json` | Recalculate common runner hashes; same experiment id, criteria, prompts, datasets and application inputs. The amendment follows an observed holdout infrastructure incident; it is not a new pre-holdout freeze. |
| `Makefile`, `.dockerignore` | Include recovery tests in fast suite; selectively include recovery reference fixture in Docker test build context; production image does not copy evaluation reports. |
| `pyproject.toml`, `uv.lock`, Compose files | Version metadata and image tags 0.15.2. API version stays 0.15.1 because application sources are byte-identical. No dependency changes. |
| `tests/test_recovery.py`, `tests/test_candidate.py` | Migration, exact prefix, tamper rejection, no rerun of known quality miss, 29 remaining tasks, one safe retry only, bounded diagnostics and fixture version update. |

Not changed: prompt/model, RAG/embedding code, data, app/tool code, semantic rubric, security, worker count, timeouts or LLM retry settings. Future ambiguous infrastructure failures and exhausted seed retries still fail closed; no general bypass or deletion of failed measurements. The original cause of the seed failure is unknown.
