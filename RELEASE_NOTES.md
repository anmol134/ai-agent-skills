# AROCE v0.5.0 — release notes

**Validation snapshot: 29 December 2026.** v0.5.0 uses the exact reviewed RC2 implementation and documentation/manifest-only version changes. Published versions are listed on the [GitHub Releases page](https://github.com/anmol134/ai-agent-skills/releases).

## Scope
The v0.4.0 stable CLI, state schema, installer, existing commands and defaults are retained. RC1 introduced [explicit source-pinned mechanical queries](docs/mechanical-queries.md) and a guarded local result API, without automatic provider integration. RC2 added a separate POSIX-only [AX1 compact exact projection command](docs/compact-exact.md), `ax.py` and an optional locally invoked `ax` executable. AX1 uses the unchanged Python AST and JSON pointer engines, and preserves the literal untrusted-source marker, source path, SHA-256, exact spans and types or values. Strict framing supports raw or escaped exact results and optional fresh-source verification. No global install of aliases, persistent PATH changes, credential, mandatory dependency, background service or inferred authorization. Unsupported-platform calls hold before any source read. The original Windows core is unchanged.

## Exact RC2 runtime validation

Tested runtime: RC2 commit `e72f1005c8e70387b53468535f3c9292306aadd6`, tree `79329a0b099ed664f6df92b9ace8b45227c3072c`. Its reviewed source archive SHA-256 is `ff67dfd6c7f5ec753e8e01ac0b7cd681f4bd17e672adc66f6ee3212f77f6861c`. The documentation and manifest version changes do not modify any runtime, executable, installer, tests, CI workflow or skill instructions.

| Actual platform/interpreter | Where tested | Regression | Additional field evidence |
|---|---|---:|---|
| Ubuntu CPython 3.11 | GitHub-hosted RC2 | 552/554 pass; 2 expected skips | Workflow platform/portability checks |
| Ubuntu CPython 3.12 | GitHub-hosted RC2 | 552/554 pass; 2 expected skips | Workflow platform/portability checks |
| Windows CPython 3.11 | GitHub-hosted RC2 | 454/554 pass; 100 expected skips | Platform/portability and PowerShell registration/removal |
| Windows CPython 3.12 | GitHub-hosted RC2 | 454/554 pass; 100 expected skips | Platform/portability and PowerShell registration/removal |
| macOS Apple Silicon CPython 3.11 | Native exact Git checkout, history present | 552/554 pass; 2 expected skips | Platform/portability step; 21/21 field checks |
| macOS Apple Silicon CPython 3.12 | Native exact Git checkout, history present | 552/554 pass; 2 expected skips | Platform/portability step; 21/21 field checks |

Across those six actually tested platform/interpreter combinations: **3,116 passed, 208 expected skips, zero failures**. They comprise four hosted jobs and two native Mac runs. The [RC2 hosted Actions run](https://github.com/anmol134/ai-agent-skills/actions/runs/52527624110) had four successful required Ubuntu/Windows jobs; both hosted macOS jobs were still queued at this snapshot. Native Mac results are not a claim that six hosted jobs passed. The normal protected-main pull request and the four required hosted status checks govern version promotion.

Windows skips are expected POSIX-only cases, including the 12 positive AX1 tests; actual Windows AX1 HOLD and refusal-before-source tests passed in both Windows interpreters. AX1 does not execute on Windows. The native POSIX runs exercised positive AX1 behavior. An additional separate Linux extracted RC2 archive run recorded 551/554 with three expected skips (the historical Git-checkout case additional) and 21/21 field checks; it is not counted again in the six-combination total.

Further RC2 evidence: all 73 focused protocol/edge cases and 180 seeded source cases passed on Linux, 720 checks plus 180 negative source/order mutations rejected; actual isolated repeat skill registration/removal and transient per-process executable use passed 108 checks, including 24 alias and 12 linked-script outputs. No automatic alias installation or user configuration change. The decoder validates a frame, not its authenticity; explicitly verify the returned evidence against the fresh authorized source for consequential uses.

## Scoped exact-retrieval benchmark

A matched 12-task local comparison used selected public v0.4.0 exact Python definitions and typed JSON fields, and separately measured the question, explicit invocation and returned text using `o200k_base`. All paths, source hashes, definition spans/types/bodies and typed values were verified. No model/provider was called in this comparison, and no billable or cached-token metering was performed.

| Actual method | Exact | Visible offline text tokens |
|---|---:|---:|
| Existing RC1 built-in command | 12/12 | 6,502 |
| AX1 short explicit POSIX command | 12/12 | 5,628 |
| AX1 with counted first-use schema/wrapper/PATH text | 12/12 | 5,845 |
| Context Mode 2.2.25 prepared CLI, earlier JSON output | 12/12 | 6,287 |
| Context Mode 2.2.25 prepared short CLI, same AX1 format | 12/12 | 5,772 |
| Direct native prepared short CLI, same AX1 format | 12/12 | 5,592 |

AX1 reduced visible text tokens by 13.44% versus RC1 (10.10% including the one-time 192-token schema, 14-token wrapper and 11-token PATH setup sensitivity). It was 2.49% lower than the fair same-format Context Mode comparator, while the native same-format helper was 0.64% lower than AX1. The native and Context Mode helpers can implement the same lossless envelope; there is no exclusive or universal winner. Forced escaped transport may reduce the gain. These are actual local tool text/tokenizer results, not whole-session/model input and output, provider allowance, billed cost, cache savings, broader tool quality or latency guarantees. [Exact method and boundaries](docs/compact-exact.md) · [Context Mode v2.2.25 release](https://github.com/mksglu/context-mode/releases/tag/v2.2.25).

Do not publish the private QA material, copy source-available competitor code, or infer permission to run arbitrary commands. The source remains MIT-licensed and new AX1 code is independently authored. Repository maintenance uses the documented protected-branch release workflow; publication, tag, merge and host changes remain distinct actions.

---

## Historical RC1 verification (before RC2)

This candidate preserves the v0.4.0 stable local core, state schema, installer, existing commands, and defaults. It adds an explicit, optional POSIX source-pinned mechanical query workflow and trusted-host result obligation guard. No new dependency, credential, network operation, background process or automatic provider integration.

### RC1-specific qualification
| Environment | Exact candidate regression | Field/installation |
|---|---|---|
| Linux x86-64 CPython 3.12.16 | 537 passed / 540 run; 3 expected skips | 21/21 |
| macOS Apple Silicon CPython 3.12.16 | 537 passed / 540 run; 3 expected skips | 21/21 |
| macOS Apple Silicon CPython 3.11.18 | 537 passed / 540 run; 3 expected skips | 21/21 |

Total: **1,611 passed, 9 expected skips, zero failures; 63/63 field checks.** The skips are native Windows-only tests, historical Git-source fixture unavailable in extracted archives, and the actual unsupported-platform check on POSIX. At that RC1 checkpoint the unsupported-platform policy had only been simulated locally; the subsequent RC2 hosted Windows results are reported separately above. Linux CPython 3.13 completed 536/539 with three expected skips on the preceding one-test revision; that is separate preliminary evidence, not final support or a final-matrix pass. The existing core implementation and prior tests are byte-identical to v0.4.0.

Real public release inventory: 438 verified members across six releases, 60 exact queries independently compared with SQLite; ten invalid/partial/tampered cases refused per Mac and Linux in the preceding R16 checkpoint. In two paired, same-machine Linux runs, the new batch path matched every result: 8.984s → 0.129s and 7.768s → 0.151s (98.33% lower mean elapsed time). Actual CLI: 0.293s. Both routes used zero model calls; this is a bounded local elapsed-time benchmark, not token or billed-cost savings. Hardware, workload and filesystem cache limit generalization.

Private preceding tool tests established exact local lookup and actual tool use on Apple Foundation Models, including a scoped 21.13% lower total session token count for a compact lookup; reduction was entirely cached input and a native alternative matched it. This does not establish ordinary Codex-wide savings or commercially billed savings. The provider adapter itself is not shipped as an automatically active service.

A fresh Linux extraction of the exact candidate implementation also passed 537/540 with the same three expected skips and 21/21 field checks. The later main-branch local-trial documentation and feedback form are retained exactly; the existing v0.4.0 disposable trial script passed its five-step walkthrough against the published archive.

At the private RC1 qualification checkpoint, subsequent hosted/native validation and promotion had not yet occurred. The optional mechanical feature refused on non-POSIX before reading any input; existing Windows core code remained unchanged. See the later RC2 validation snapshot above.

RC1 historical results do not imply later hosted validation or publication, generalized provider allowance savings, full Codex activation, external production verification, or model quality improvement.

[Mechanical workflow and threat model](docs/mechanical-queries.md) · [Previous v0.4.0 release notes](docs/release-v0.4.0.md).
