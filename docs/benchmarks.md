# Historical benchmark notes

For the v0.4.0 offline exact-retrieval comparisons with Context Mode, RTK and LeanCTX, see [current benchmarks](v0.4.0-benchmarks.md). The following earlier measurements are historical and not equivalent to provider-billed token savings.

# Benchmark methodology

In the original five-project evidence-retrieval benchmark, the consumer requested the first line and source path of 16 handoff files twice and retained its first answers. The baseline returned whole files on both requests. AROCE indexed each source, returned a bounded first extract and returned a duplicate reference on the repeat. Evidence digests matched in all five projects.

The baseline returned 146,248 bytes. AROCE returned 6,454 bytes including serialized compact-result metadata. The measured reduction in **repeated evidence-retrieval data size was 95.59%**, calculated as 100 × (146248 − 6454) / 146248. Each path opened source files 32 times. The optimized path paid for initial hashing and bookkeeping. Three fresh-store trials per project supplied median process measurements. These historical inputs stay private.

Both benchmark arms used local execution and zero model calls. Actual Codex subscription usage, rate-limit savings and local LLM routing remain unverified. A fresh consumer that has lost previous evidence must request it again.

For an independent comparison, use your own files and a fresh state directory, run both retrieval strategies on identical requested ranges, serialize and count returned bytes, and compare the resulting evidence hashes. Record cold and repeat time, peak RSS, and source opens separately. Report the chosen data, ranges and retained context alongside any percentage.

## v0.2.0 paired results

The offline harness compared the same three documents, source identifiers and required constraints with v0.1.0. It counted serialized CLI output, including metadata. The warm consumer retained the first response.

| Request | v0.1.0 bytes | v0.2.0 bytes | Reduction |
|---|---:|---:|---:|
| Cold lookup | 16,535 | 1,862 | 88.74% |
| Repeat lookup | 1,198 | 838 | 30.05% |
| Both requests | 17,733 | 2,700 | 84.77% |
| Known line, expanded | 214 | 214 | 0% |

All three constraints were recovered. For exact matching, ripgrep returned 123 bytes with line numbers. Across successful and failed build fixtures, v0.2.0 summaries included seven of seven required items, versus four of seven in v0.1.0 summaries. Both versions retained the original logs. Summaries grew versus v0.1.0 and used about 90% fewer bytes than the original progress-heavy logs. The 48-manifest fixture returned 496 bytes cold and 472 bytes warm.

Token consumption, development-session overhead in tokens, provider allowance savings and end-to-end objectives per 1,000 tokens remain unmeasured. The proposed 80% repeat target depends on the comparator. Against the v0.1.0 warm response the improvement was 30.05%. [Fixtures, timings, comparator limitations and reproduction](v0.2.0-candidate.md)
