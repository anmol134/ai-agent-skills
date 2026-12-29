# AROCE v0.5.0-rc.2 — private candidate, optional AX1

This candidate preserves RC1's implementation, state, existing installer, workflow, existing tests and default behavior. Adds separate POSIX-only `ax.py` / local executable `ax`, lossless compact source-framing for the existing Python AST/JSON pointer engines, strict decoder and optional fresh-source verifier. Non-POSIX refuses before source reads; full existing Windows core unchanged. No global alias setup, new dependency, provider or automatic routing. The optional command is documented in [compact-exact.md](docs/compact-exact.md).

The scoped private comparison showed 12/12 exact tasks, 5,628 visible offline tokens versus RC1 6,502; 5,845 with the explicitly counted first-use framing/wrapper/PATH setup. Equal-format short Context Mode 5,772; equal-format native 5,592. No real provider, billing, generalized quality or cross-platform support claim. Exact RC2 full regression and install/field evidence belong to its private qualification package; public release requires developer review, owner approval, and actual hosted/native gates. No public RC2 release.

The RC1 qualification below is historical source baseline evidence, not a claim those tests ran on every RC2 platform.

---

# AROCE v0.5.0-rc.1 — private release candidate

This candidate preserves the v0.4.0 stable local core, state schema, installer, existing commands, and defaults. It adds an explicit, optional POSIX source-pinned mechanical query workflow and trusted-host result obligation guard. No new dependency, credential, network operation, background process or automatic provider integration.

## Verification status
| Environment | Exact candidate regression | Field/installation |
|---|---|---|
| Linux x86-64 CPython 3.12.16 | 537 passed / 540 run; 3 expected skips | 21/21 |
| macOS Apple Silicon CPython 3.12.16 | 537 passed / 540 run; 3 expected skips | 21/21 |
| macOS Apple Silicon CPython 3.11.18 | 537 passed / 540 run; 3 expected skips | 21/21 |

Total: **1,611 passed, 9 expected skips, zero failures; 63/63 field checks.** The skips are native Windows-only tests, historical Git-source fixture unavailable in extracted archives, and the actual unsupported-platform check on POSIX. The Windows compatibility policy was simulated locally; the final candidate has not been run natively on Windows. Linux CPython 3.13 completed 536/539 with three expected skips on the preceding one-test revision; that is separate preliminary evidence, not final support or a final-matrix pass. The existing core implementation and prior tests are byte-identical to v0.4.0.

Real public release inventory: 438 verified members across six releases, 60 exact queries independently compared with SQLite; ten invalid/partial/tampered cases refused per Mac and Linux in the preceding R16 checkpoint. In two paired, same-machine Linux runs, the new batch path matched every result: 8.984s → 0.129s and 7.768s → 0.151s (98.33% lower mean elapsed time). Actual CLI: 0.293s. Both routes used zero model calls; this is a bounded local elapsed-time benchmark, not token or billed-cost savings. Hardware, workload and filesystem cache limit generalization.

Private preceding tool tests established exact local lookup and actual tool use on Apple Foundation Models, including a scoped 21.13% lower total session token count for a compact lookup; reduction was entirely cached input and a native alternative matched it. This does not establish ordinary Codex-wide savings or commercially billed savings. The provider adapter itself is not shipped as an automatically active service.

A fresh Linux extraction of the exact candidate implementation also passed 537/540 with the same three expected skips and 21/21 field checks. The later main-branch local-trial documentation and feedback form are retained exactly; the existing v0.4.0 disposable trial script passed its five-step walkthrough against the published archive.

**Pending external release gate:** current native Windows/hosted CI matrix and owner approval of the exact file set. No push, tag, merge, public release or account change occurred. The new optional mechanical feature refuses on non-POSIX before reading any input. Existing Windows core code unchanged.

Current release gate: review final source, exact SHA-256, regression/field/install results, supported platform limits and license; approve any repository push/tag separately. No claim of general provider allowance savings, full Codex activation, external production verification, or model quality improvement.

[Mechanical workflow and threat model](docs/mechanical-queries.md) · [Previous v0.4.0 release notes](docs/release-v0.4.0.md).
