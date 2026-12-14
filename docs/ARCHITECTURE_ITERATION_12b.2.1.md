# Architecture — iteration 12b.2.1 (0.15.1)

## As-is (0.15.0)

One sequential runner, one Compose project in reuse mode. BGE-M3 remains warmed; PostgreSQL, NimbusDesk, Jaeger, seed and Empath are recreated between scenarios. The existing initial-state checks protect against carryover. Attempts were written after completion. Baseline dev ran 24 cases in 21:48.

## To-be (implemented)

```
Host scheduler (bounded ThreadPoolExecutor; sole report writer)
  |-- worker 1: private Docker network, project, PostgreSQL, NimbusDesk, Jaeger, seed, Empath
  |-- worker 2: same isolated topology with unique names and credentials
  |-- optional workers 3/4
  `-- one BGE-M3 encoder container, connected to each private worker network
```

Encoder starts and passes its health probe before connecting it to each worker network under DNS alias `embeddings`. No other application container joins another worker network; no host ports. Each network is external to its worker's Compose lifecycle but owned by this invocation. The encoder remains on its original network for model retrieval. The encoder is stateless with serialized inference through its existing lock; only synthetic evaluation input is sent. Worker secrets are generated separately. This topology is not a new multi-tenant production security boundary.

One task at a time per worker; fresh mutable services and volumes for each attempt. No TRUNCATE/reset-in-place optimization. Same existing readiness, index seed, snapshot checks, grading, and API limits. The scheduler drains active tasks on a stop, records failures, and never reissues a recorded attempt. The caller thread writes JSONL with fsync and atomic summary/progress. Setup/cleanup failures are explicit; cleanup targets only invocation-specific resources and retains the shared Hugging Face cache. A per-checkout file lock prevents simultaneous benchmark suites. Hard termination cannot guarantee cleanup or exactly-once paid execution.

Runtime settings are compared across all rows; first-wave attempts may run before the first runtime is observed, but incompatible rows are rejected and retained as infrastructure failures. Formal comparison requires matching mode/worker count/stop threshold, exact frozen configuration and data, all planned rows and verified completion/cleanup, state evidence and semantic review. Two profiles differ only in prompt path. Shared encoder contention, host contention and provider quotas can affect latency; measure separately from load benchmark. No actual Docker topology acceptance yet.
