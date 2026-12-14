# Changes 12a.2 → 12a.3

Base: user-supplied `12a2.zip`, sanitized. Preserve all resolved third-party versions. The actual diff is `iteration-12a.2-to-12a.3.diff`; it excludes `.env` and generated caches.

| File | Change and rationale |
|---|---|
| `src/empath/observability.py` | Attach safe tool name/outcome/error type, attempt index, trusted prompt hash, model parameters where available. Calculate configurable USD cost from disjoint input/cache/output counts. Refuse missing normalized cache counters by default. Track partial cost totals and handle fragmented SSE frames; observe first text after successful ASGI send. |
| `src/empath/reliability.py` | Bind callback fallback parent to attempt context; pass actual tool name; detect ToolMessage error status; pass error type only. Repeated-tool budget now uses callback name when available. |
| `src/empath/api.py` | Pass budget to preparation for prompt hash; explicit streaming attempt span; include estimated cost/counter coverage in metadata logs. |
| `src/empath/jaeger.py` | Read-only Jaeger v3 fetch, metadata projection, deduplication and missing-parent detection. |
| `tests/test_observability.py`, `tests/test_jaeger.py` | Five additional tests for cost, tool metadata, callback parent, split SSE, and trace projection. |
| `tests/test_tools.py` | Preserve user's working numeric assertion; remove duplicate final assertion. |
| `.env.example` | Optional Kimi pricing, date/source; no real credentials. |
| `pyproject.toml`, `uv.lock` | Project version 0.13.3 only; pytest cache under `/tmp`. All third-party pins remain. Offline lock check passed. |
| `compose.yml`, `compose.embeddings.yml` | Image tags 0.13.3; existing volumes and service topology preserved. |
| `README.md`, `CHANGELOG.md`, `docs/` | Upgrade instructions, actual evidence, limitations and historical snapshots. |

## Pricing snapshot

Source: https://platform.kimi.ai/ (public Kimi K3 model pricing, checked 2026-12-13). USD per 1M tokens: input 3.00, cache hit 0.30, short-lived cache write 3.00, output 15.00. These are configurable estimates, not an invoice. Cache duration, discounts, actual provider usage details, possible duplicate usage in streaming, and normalization must be reconciled with provider billing before claiming accurate costs. Unknown pricing or cache details are reported explicitly; do not silently assume all tokens are uncached.
