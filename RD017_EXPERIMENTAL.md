# RD017 experimental: bounded optional provider inspection

RD017 extends the RD016 review-latch candidate. It makes the optional local Codex App Server client fail closed on invalid replies, exhausted budgets, or timeout. It does not change the default prompt policy or make model calls.

- Provider input/output uses newline-delimited JSON. Limits: 256 KiB per frame, 8 MiB and 4,096 frames aggregate, 8 queued input frames, 18 seconds for the shared exchange. Model paging permits at most 16 pages, 2,048 entries and 512 characters per continuation cursor.
- Shutdown gives the immediate subprocess two bounded waits of 0.5 seconds each. Its I/O threads own their pipes. This is not an OS sandbox or process-tree containment guarantee. The deadline does not preempt operating-system process creation.
- Catalog lookups don't hold a SQLite write transaction. A reservation opens an immediate write transaction only after the result is validated and rechecks the allowance before writing. Ambiguous or malformed catalog selections are rejected.
- Optional integration is not certified against live Codex or native Windows in this checkpoint. A model listed in a catalog is not proof of access or entitlement.

Reference: [OpenAI Codex App Server documentation](https://developers.openai.com/siwc/token-sharing-open-source/codex-app-server). No external provider or installed Codex was invoked in the fixture tests.
