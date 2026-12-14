# RC1 supplement

See [SUBMISSION_RC1.md](SUBMISSION_RC1.md) and [RUN_TESTS.md](../RUN_TESTS.md). Frozen application and evaluation unchanged.

# Architecture — 0.15.2 Evaluation Recovery

## Before
Two isolated workers share a warmed BGE-M3. Parallel Compose startup occasionally failed at seed. Runner preserved every completed result, drained the other worker, and refused resume after any infrastructure stop.

## After
- Same independent networks, DBs, services and seed fixtures. One shared mutex covers Compose startup through readiness (not model generation), reducing concurrent seed contention. This is intentionally broader than a seed-only mutex to avoid changing Compose dependency behavior.
- Attempt stages: startup → initial-state validation → scenario → diagnostics → cleanup. Retry once only if startup failed with CalledProcessError, seed exited 1, Empath remained created, no scenario steps, and cleanup succeeded. Store original setup failure in `infrastructure-<repeat>-<case>.jsonl` before retry. If retry fails, stop normally. Never retry post-start ambiguity or quality/safety/provider failures.
- Known interrupted run: offline migration of verified original 0.15.1 report to new checkout's reports directory. Preserve original 20 rows, manifest, summary and invocation log in `original-0151/`; canonical attempts retain 19 exact rows including eval-16 failure; eval-20 setup error archived separately. New manifest uses common 0.15.2 freeze. Resume schedules missing 29 keys. Original report SHA-256 and retained prefix validated again on resume and formal comparison.
- No generic infrastructure-stop bypass. Further exhausted retries require diagnosis and explicit recovery design. Hard termination before durable record remains a possible billing duplication risk.

Experimental caveat: 19 baseline attempts used 0.15.1 parallel startup, remaining baseline and candidate use serialized startup under 0.15.2. Both have two workers and identical application settings. Keep quality data, disclose scheduling/time confound; not a strictly matched latency experiment. Startup lock may reduce throughput; no measured new speedup yet.
