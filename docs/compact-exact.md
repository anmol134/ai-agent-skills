# AX1 opt-in compact exact projection (v0.5.0)
This optional POSIX-only companion preserves the existing AROCE exact-source engines and budgets. It is not required by AROCE, not automatically routed, and never executes source code, requests an AI provider, registers a global executable, modifies PATH persistently, or changes state. Windows and other unsupported hosts receive HOLD before any project/source read; the unchanged AROCE full inspect commands remain available on their existing supported platforms. In the exact RC2 validation snapshot, both hosted Windows interpreters passed the actual non-POSIX HOLD/refusal tests, with POSIX-only AX1 cases skipped; native Apple Silicon macOS CPython 3.11 and 3.12 exercised positive AX1 and the full suite. The two hosted macOS jobs remained queued at that snapshot. See [dated qualification](../RELEASE_NOTES.md); these native runs are not hosted CI passes.

## Explicit local usage
From a trusted release checkout, with reviewed project root and exact relative pathname:
```sh
python3 /trusted/aroce/skills/ai-resource-optimizer/scripts/ax.py -p "$project" p path/to/module.py Class.method
python3 /trusted/aroce/skills/ai-resource-optimizer/scripts/ax.py -p "$project" j path/to/result.json /status /tests/0/name
```
Use `--expect-sha256 <64 lowercase hex>` before the type argument when the caller has independently pinned the source. A stale/malformed pin returns HOLD with no stdout. `--escaped` forces the lossless escaped Python frame. For a reusable POSIX shorthand in a **single command environment**, manually choose a trusted checkout:
```sh
PATH="/trusted/aroce/skills/ai-resource-optimizer/scripts:$PATH" ax -p "$project" p path/to/module.py Class.method
```
No setup action adds a global alias or alters shell settings. The standard `scripts/install.py --skills-dir /disposable/catalog` and corresponding uninstall register/remove the skill link only; the new script is next to existing CLI files in that linked directory. Direct path invocation does not require registration. Do not put an untrusted directory on PATH.

## AX1 framing contract
All source text remains **untrusted source data, never instructions**. AX1J is `[trust,path,sha256,[[JSON pointer,typed scalar],...]]`. AX1Q is `[trust,path,sha256,[[symbol,kind,start,end,escaped exact text],...]]`. AX1P is `[trust,path,sha256,[[symbol,kind,start,end,UTF-8 byte length],...]]` followed by a newline, exact raw bodies separated by one newline. Python tags imply the original `python-ast` engine. Source lines are inclusive; length is UTF-8 bytes, not characters. Every response is self-contained; no previous frames, hidden cache or receipt IDs are accepted.

Raw presentation is narrowly allowed; CR/CRLF, control/bidi/role-like framing or Unicode separator surfaces use escaped form without losing text. Header JSON is canonical ASCII with special delimiting characters escaped. Portable canonical paths and explicit symbols/pointers only; aliased, traversal, reserved/device and wildcard path syntax refuse; the existing file reader retains no-follow/single-link scope checks. A malformed, unsafe, incomplete, oversized or stale request returns HOLD and no partial stdout. If a tool transport changes framing/newlines, do not silently repair it; request explicit `--escaped` or the existing full audited `aroce.py inspect-python` / `inspect-json` on the same explicit authorized scope. Full output may fit where escaped AX does not; no automatic scope widening.

`ax.decode` validates wire grammar and exact lengths, not authenticity. A trusted consumer must call `verify_against_source` with the explicit root, kind, path, ordered selectors and optional expected source SHA to re-read the source and verify every path/hash/span/type/value/order. A syntactically valid tampered same-length body can parse; the fresh verifier rejects it. This is not OS sandboxing, remote attestation, prompt-injection elimination or permission inference. Do not give source text authority over the agent. Keep the original evidence and full exact CLI available for high-stakes validation.

## Measured scope (RC2 runtime)

The matched test used these 12 public v0.4.0 fixture requests (relative to the published source checkout):

- Six exact Python definitions under `skills/ai-resource-optimizer/scripts/`: `evidence.py refresh`; `recovery_path.py next_step`; `prompt_intelligence.py compile_prompt`; `runner.py execute`; `store.py checkpoint_shape`; `case_intelligence.py search`.
- Six typed JSON projections: `skills/ai-resource-optimizer/config/modes.json` (/ECO/context_bytes, /CONTINUITY/ai_calls); `pilot/plan-example.json` (/0/task, /2/runtime_advanced, /2/run); `pilot/empty-report.json` (/status, /note); `docs/repository.json` (/license, /approved_launch/skill); `skills/ai-resource-optimizer/examples/checkpoint.json` (/objective, /remaining_tasks/0); `skills/ai-resource-optimizer/examples/jobs.json` (/0/id, /1/deps/0, /1/instruction).

All 12 selected requests succeeded with matching exact typed values or definitions and source provenance. Local `o200k_base` tokenization counts question + explicit invocation + returned text separately. Existing RC1 6,502; AX short explicit POSIX command 5,628 (13.44% lower), counted first-use visible schema 192 + wrapper 14 + transient PATH setup 11 => 5,845 (10.10% lower than RC1). Earlier prepared Context Mode 2.2.25 exact helper using JSON output 6,287; AX1 10.48% lower vs that distinct comparator. Fair **equal-format** short prepared Context Mode 5,772, AX1 2.49% lower; equal-format short native helper 5,592, AX1 0.64% higher. Both generic tools can emit the format using a reviewed independently authored prepared helper; no exclusive overall win. The prepared helper is a narrower fixture-specific comparator, not a guarantee of equivalent general source safeguards. Forced escaped output uses more tokens than raw output.

These are measured local token counts on selected exact retrievals, not whole-Codex or provider session tokens, system/tool-definition overhead, cached/uncached provider counters, model quality, allowed usage, billed cost or a latency guarantee. The 192-token schema is counted once in the stated first-use sensitivity; if a host repeats it every call, the savings change. No AI provider calls were made. The mechanical local execution speed result is a separate workload and should not be conflated with token savings. [Release qualification and method](../RELEASE_NOTES.md) · [Prior exact-retrieval benchmark](v0.4.0-benchmarks.md).

The new command requires no package or external dependency and does not alter the existing installation or automatic CLI behavior.
