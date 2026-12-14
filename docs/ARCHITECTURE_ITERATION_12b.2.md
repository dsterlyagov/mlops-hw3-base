# Architecture — iteration 12b.2 (0.15.0)

## As-is (0.14.1)

`make eval` -> `evaluation/run.py` -> one profile (baseline) -> isolated Compose project -> worker -> `/chat/stream` -> native Deep Agents -> Kimi + NimbusDesk tools/RAG/memory. OTel exports to disposable Jaeger. Runner stores attempt, state, safe evidence and metrics; `review.py` computes reviewed metrics from explicit per-attempt labels. Reuse retains only loaded BGE-M3; all mutable services/volumes are recreated and initial-state checks are enforced. Historical dev completed all 24 cases with clean initial state. Comparison required manual ad-hoc analysis, and profile selection was hard-coded to baseline.

## To-be / implemented (0.15.0)

```mermaid
flowchart TD
  CLI[make eval CONFIG=baseline or candidate] --> Lock[verify frozen protocol]
  Lock --> B[Baseline config: original prompt]
  Lock --> C[Candidate config: evidence policy v2]
  B --> Common[Same runtime and isolated runner]
  C --> Common
  Common --> App[Empath API / SSE + native agent]
  App --> LLM[Kimi K3 low]
  App --> RAG[Same BGE-M3 and pgvector]
  App --> Tools[Same NimbusDesk HTTP and memory]
  Common --> Evidence[Manifest / attempts / summary]
  Evidence --> Review[Explicit semantic review]
  Review --> Compare[Matched-run comparison]
  Compare --> Gate[Eligible / keep baseline / inconclusive]
```

Only the prompt path branches at agent configuration. The business and security implementation is identical in both profiles. The prompt strengthens strategy; it does not disable native filesystem tools programmatically and is not an access boundary. Authorization is enforced by existing services and SQL filters. Candidate cannot be considered automatically safe or released until tested.

`src/empath/evaluation/protocol.py` is a host-side pure-stdlib reproducibility guard. `configs/evaluation/experiment.json` fixes the two prompt digests, code and shared input hashes, evidence reference and acceptance criteria. The runner checks source inputs before starting, records the freeze-file digest, verifies the runtime prompt version and existing configuration bounds. `evaluation/compare.py` requires matched complete runs and reviewed labels, checks all attempt keys/definitions/reset checks, runtime equality other than prompt and same protocol, recomputes aggregate and reviewed metrics, emits JSON/Markdown. It retains failures, does not estimate absent cost as zero, and marks historical dev comparison diagnostic only.

## Runtime, persistence and compatibility

Normal production profile unchanged. Both experimental arms use the same 0.15.0 image label, separate test project/volumes, same model, endpoint, timeout, pricing, embeddings, index revision and corpus. Existing DB schemas and checkpoints unchanged. Production rollback demonstration is deferred to 12c. The new frozen manifest format intentionally rejects resume of a 0.14.1 run; use original version to resume it. Complete historical evidence is imported only for diagnostic review, not migrated into formal results. Future iterations should retain this version to reproduce the experiment.

## Known limitations

Real Candidate behavior has not been measured. Provider failure remains possible; no SDK retries added and no provider modification. Longer prompt can raise token usage. Full raw model context not retained; security checks rely on safe evidence, explicit reviews and state. Price/caching accounting may be incomplete. No statistical significance claim on two repeats. No load or final release gate/rollback yet. No production service has been changed or invoked by this package creation.
