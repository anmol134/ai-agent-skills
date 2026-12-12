# AI Agent Skills v0.2.0

AI Resource Optimizer adds ranked, expandable evidence retrieval and byte-offset inspection of captured job logs. Installation requires Python 3.11+ on macOS or Linux. Runtime dependencies remain in the standard library.

| Scope | Release disposition |
|---|---|
| Context budgets, indexing and deduplication | Implemented per-request evidence-byte limits, ranked eight-line passages, line ranges, source hashes, incremental refresh, selected-file deletion handling, duplicate receipts and explicit expansion. Metadata consumes additional bytes. Receipts assume retained context. |
| SQLite and repository navigation | Implemented FTS5/BM25 with a portable ranking fallback. Existing ripgrep remains useful for exact lookup. Deferred the Aider-style symbol map pending a representative cross-file benchmark. |
| Terminal output | Implemented conservative progress filtering, explicit overflow indication, preserved exit status, full local logs and expandable byte ranges. Unknown output still needs review. |
| RTK and Context Mode | RTK adapter deferred because the binary was unavailable for a paired test. Declined Context Mode integration after its local wrapper retained the required diagnostics without reducing the progress-heavy fixtures. Neither adds a release dependency. |
| Stable context and checkpoints | Retained existing revisioned handoffs, cache validation and opt-in evidence expansion. Progressive loading and stable instruction prefixes are workflow guidance. Host-controlled prompt caching and compaction remain unmeasured. |
| System profiling | Implemented optional local OS, CPU, memory, disk, selected runtime/tool/skill and Metal-framework detection. GPU execution and local LLM routing remain unverified. |
| Usage tracking | Implemented official account summary reads and parsing of explicitly exported thread-token snapshots. Existing rate-limit reads and caller-recorded objective events remain available. Per-task model calls, actual context utilization, event delivery, net token savings and allowance savings remain unverified. |
| Follow-on features | Deferred model routing, predictive repair, deep research, adaptive setup and autonomous orchestration. |

The three-file benchmark returned 84.77% fewer serialized bytes across cold and repeat requests than v0.1.0. Both arms recovered all three required constraints. See the [benchmarks](benchmarks.md), [migration and rollback guide](installation.md) and [candidate acceptance evidence](v0.2.0-candidate.md).
