# Benchmark methodology

In the original five-project evidence-retrieval benchmark, the consumer requested the first line and source path of 16 handoff files twice and retained its first answers. The baseline returned whole files on both requests. AROCE indexed each source, returned a bounded first extract and returned a duplicate reference on the repeat. Evidence digests matched in all five projects.

The baseline returned 146,248 bytes. AROCE returned 6,454 bytes including serialized compact-result metadata. The measured reduction in **repeated evidence-retrieval data size was 95.59%**, calculated as 100 × (146248 − 6454) / 146248. Each path opened source files 32 times. The optimized path paid for initial hashing and bookkeeping. Three fresh-store trials per project supplied median process measurements. These historical inputs stay private.

Both benchmark arms used local execution and zero model calls. Actual Codex subscription usage, rate-limit savings and local LLM routing remain unverified. A fresh consumer that has lost previous evidence must request it again.

For an independent comparison, use your own files and a fresh state directory, run both retrieval strategies on identical requested ranges, serialize and count returned bytes, and compare the resulting evidence hashes. Record cold and repeat time, peak RSS, and source opens separately. Report the chosen data, ranges and retained context alongside any percentage.
