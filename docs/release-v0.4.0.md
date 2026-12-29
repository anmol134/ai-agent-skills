# AROCE v0.4.0 — stable local core

Prepared 2026-12-22 for release under the MIT license. Scope: offline local evidence retrieval, trusted local jobs, verified checkpoints and recoverable state. Optional provider/Codex integration and model-assisted prompt advice remain experimental or advisory; this release does not claim live provider token or allowance savings, automatic host-wide activation, or general task-quality improvements.

## Changes
- Exact scalar JSON pointer projection, bounded and stateless.
- Exact Python qualified source span extraction and paginated declaration outline using the standard library. SHA-256 provenance, explicit scope, original decoded line endings and decorators, no imports or execution.
- Output budgets fail closed; ambiguous or unsupported sources return errors with ordinary scoped search/read as fallback.
- Existing simple keyword and ranked search defaults remain unchanged. No new mandatory runtime dependency.
- Scoped passage-receipt lookup index and same-checkout installer race recovery.

## Verification
| Environment | Regression results | Field checks |
|---|---|---|
| Linux x86_64, CPython 3.11.18 (extracted distribution) | 448/450 passed, two expected skips: native Windows reparse and frozen historical Git schema | 21/21 |
| Linux x86_64, CPython 3.12.16, SQLite 3.55.0 (extracted distribution) | 448/450 passed, two expected skips: native Windows reparse and frozen historical Git schema | 21/21 |
| macOS Apple Silicon, CPython 3.12.16, frozen historical Git source | 449/450 passed, one expected Windows-only skip; historical migration passed | 21/21 |
| Windows Server 2025 AMD64, CPython 3.12.10, frozen historical Git source, preceding test fixture revision | 450/450 passed, zero skips; targeted native reparse, capture and Windows policy checks passed | 21/21 |

All native checks use identical implementation bytes; two test-only fixture writes explicitly specify LF. The initial Windows regression passed 448/450: tests incorrectly expected LF in files written with Windows default CRLF, although projection correctly preserved the source. The fixtures were corrected to emit literal LF; the separately tested CR/LF/CRLF case and product code were unchanged. Full native retests passed after the newline correction. A subsequent Linux Python 3.11 run revealed an additional test-only assumption: invalid interspersed positional/option ordering can be rejected by argparse before AROCE emits its structured JSON error. Both parsers reject safely with exit 2, no stdout and no state. The revised fixture checks JSON on the canonical ordering and permits either diagnostic format on the alternate ordering while requiring fail-closed behavior. This fixture refinement was tested on Linux Python 3.11/3.12 and native Apple Silicon. Linux full suites took 41.972s and 48.041s respectively; 21/21 field checks passed on both. Native Windows was last tested before this final fixture-only refinement: the exact implementation passed 450/450 with the earlier fixture, including the alternate-order check; a full Windows retest of the refined fixture was not performed. No runtime change followed the successful Windows run. Linux first attempted suite in a read-only sandbox failed 126 temporary-directory setups; rerun with temporary writes enabled passed unchanged. Earlier concurrent timing failures were retained in engineering evidence; isolated runs passed. Independent direct-module adversarial checks: 161/161 passed, including 150 generated line-ending/Unicode cases. This is not a claim of coverage of every host or Python version.

The 18 selected exact-retrieval tasks were independently measured with a local tokenizer: 4,762 visible input tokens, 18/18 complete, versus 6,699 for the tested Context Mode exact-code workflow (28.91% fewer) and 37,038 for full source (87.14% fewer). The comparison includes question + invocation/extraction-code arguments + output, not system prompts, full chat history or billed usage. Context Mode returned fewer output-only tokens. See [methodology, raw aggregates, limitations and competitor versions](docs/v0.4.0-benchmarks.md). No paid model calls occurred.

Public Windows runners with CPython 3.11/3.12 subsequently exposed a test-only locale assumption: the Hindi JSON test fixture used the system default encoding (CP1252). Both jobs completed 449 tests and errored before exercising the actual UTF-8 JSON reader on that fixture. The fixture now explicitly writes UTF-8, as required by the unchanged reader; no product runtime changed. Hosted follow-up results are recorded on the GitHub release and Actions run.

## Install and rollback
See [installation and rollback](docs/installation.md), [usage](docs/usage.md), and [security policy](SECURITY.md). Verify the distribution manifest before registering. Keep the old checkout and original state backup; trial the new version against a copy. Extracted archives have no Git history, so the pinned historical Git comparison test is expected to skip; repository CI with full history performs it.

Not verified in this release: native macOS and Windows Python 3.11 matrix, full native Windows retest of final parser fixture revision, WSL, Windows/Linux ARM64, live provider billing, native live Codex activation, or external production workloads. Local subprocess permissions are those of the caller; trust only reviewed recipes.
