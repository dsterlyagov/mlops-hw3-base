# Changes: 12b.1 -> 12b.1.1 (0.14.1)

## Why

User's first dev-01 attempt had one 30.025 s Kimi call, `agent_error`, zero tool calls and 30.994 s latency. `factory.py` already allowed configuration overrides but the evaluation profile inherited timeout 30. The working JSON endpoint succeeded; exact failure class unavailable. Increase only evaluation timeout and capture safe exception classes before testing again. Setup was 69.7 s; optional encoder reuse minimizes reload while preserving fresh DB state.

| File | Change and rationale |
|---|---|
| `configs/nimbusdesk-kimi-eval.yml` | Separate copy of existing Kimi local config, only `parameters.timeout: 90` added. No prompt, embedding, retrieval or business behavior changes. |
| `configs/evaluation/baseline.json` | Select new YAML, limits timeout 120, declare provider/worker timeout 90/150. Future candidate must use same. |
| `src/empath/config.py` | Validate timeout numeric, finite positive up to 600; rejects bool/string/nonfinite/out-of-bounds. Existing factory default and override logic unchanged. |
| `src/empath/api.py` | Version 0.14.1; safe error class/cause type on current span; direct HTTPX timeout mapped to existing limit_reached. No raw error string. |
| `src/empath/reliability.py` | Forward exception class from LLM error callback, without exception text. |
| `src/empath/observability.py` | Mark LLM end success/error, label failed or unfinished call. Keep usage/cost behavior as-is. |
| `src/empath/jaeger.py` | Allowlist new safe error/outcome attributes. |
| `src/empath/evaluation/worker.py` | HTTP timeout 150, record endpoint hash and worker timeout; query fixed request/checkpoint table counts before a case. |
| `src/empath/evaluation/metrics.py` | Count failed messages, infrastructure failures, LLM error classes; preserve original quality and token/cost denominators. |
| `evaluation/run.py` | Apply profile limits; verify actual runtime settings; exact ticket bodies and empty mutable state. `reuse` only preserves BGE-M3, fresh other services/volumes each case. Plain Compose progress; bounded filtered logs and service-state diagnostic capture before cleanup. Setup/cleanup elapsed times; worker error class from safe JSON if present. Separate infra status. `--resume`, manifest equality, runtime equality, lock, invocation suffix, fsynced JSONL and atomic JSON. Stop on infrastructure/reset failure. |
| `Makefile` | `MODE`/`RESUME` parameters; isolated default, explicit paid-run confirmation preserved. |
| `Dockerfile` | Copy Dockerfile into test image for local manifest/resume test. No production image behavior change. |
| `compose*.yml`, `pyproject.toml`, `uv.lock` | Version tags 0.14.1. Lock changed only local project version; 98 resolved packages unchanged. |
| `tests/test_evaluation.py`, `tests/test_observability.py` | Seven new tests: profile and validation, selective reset commands, diagnostics redaction, atomic persistence, failure aggregation, mocked resume/hash rejection, LLM callback error metadata. |
| `README.md`, `evaluation/README.md`, `CHANGELOG.md`, `docs/*` | Upgrade, smoke, isolation and resume protocol, limitations, historical docs and full source diff. |

## Explicit non-changes

No changes to supplied `cases_dev`, `cases_eval`, own cases, tool annotations, corpus, NimbusDesk fixture, prompts, Deep Agents factory, schema, local BGE-M3 code, application tools, production YAML defaults or tariff calculation. No `.env` in archive. No paid calls made. Original diagnostic report is not embedded as a successful baseline. Only the stateless encoder is warmed; full reuse of DBs postponed to avoid state leaks. Full raw log persistence is intentionally not implemented because secrets/provider bodies may be present; structured evidence is kept instead.

## Risks

Reuse relies on Compose removing exact containers/volumes and actual checkpoint schema; tested with command mocks only. Startup failures may still require live container inspection. Interrupted before persistence can repeat a paid call on resume. Provider cache metadata can be incomplete or duplicated; no new billing assertion. Timeouts may increase waiting/cost, so validate one case first. Runtime config hashes are not provider determinism guarantees. Do not use 0.14.0 failed run to compare to 0.14.1 candidate.
