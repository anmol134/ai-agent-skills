# OpenCode initial pilot (public smoke tasks only)

Use only the four user-approved OpenCode-native models. Start with MiMo-V2.6-Flash Free; do not assume it is weaker from its name. Confirm exact provider/model ID, version if exposed, available variant, permission profile and pricing/limits before each run. No external provider fallback. Start with m01, j01, e02. If quota is available, expand to all 12. The advanced reference may be a separate manually selected ChatGPT or Gemini model for the full six-arm evaluation; never count it as OpenCode-native or pure student inference. No confidential inputs. Free offerings may change.

1. A: fresh native session with skill disabled/not loaded; send original task verbatim. A+: same model/settings, fresh session, append only `Check the output against the user's requirements; return only the requested format.` This is a simple one-pass smoke control, not the full matched-compute best-of-N control. B: same model/settings, fresh session with the candidate skill explicitly loaded and user approval for amplification. C/C+/D repeat with a separately verified advanced model. Confirm actual loaded skill version and configuration; if native cannot be isolated mark incomparable. Control all tools, timeouts, cache conditions and workspace permissions. Do not reveal `answer-key.json` or scoring code to executing model; do not use task solutions for teacher compilation. Do not grant test harness access to credentials. These public synthetic tasks are not a sealed held-out dataset.
2. Capture raw answer; for arithmetic keep the returned literal as string; for JSON parse strictly (no code fences, no surrounding prose; malformed output is a failure). Record every attempt including failures/timeouts. `status` denotes completion or failure, not correctness. Never quietly retry a native baseline. For a B workflow with retries, record one final outcome and sum all stage costs. Record exact observed usage only; use null if unavailable. `runtime_advanced` denotes actual stronger-model assistance in the workflow; report separately. Record per-stage nonoverlapping provider deltas with `prompt_intelligence.STAGES`/`METRICS`, including explicit zeros for unused stages. Unknown usage must stay unknown. Example record (illustrative identity, not actual result):

```json
{"task":"m01","arm":"A","model":"actual-provider/model","variant":"default","run":1,"environment":"isolated-test-v1","cache_regime":"fresh-unverified","status":"completed","answer":"MODEL_OUTPUT_HERE","runtime_advanced":false,"measurement_basis":"unknown","complete_accounting":false}
```

3. Append records to `records.json` as an array, then run `python -B pilot/score.py pilot/answer-key.json pilot/records.json` from package root. Reports descriptive per-arm metrics only. Null gross token cost is not zero; no subscription savings inferred. This is a usability pilot, not a release efficacy benchmark. For full benchmark use sealed disjoint items, ≥3 repetitions and matched-compute simple scaffold arms, paired comparisons, quality/noninferiority thresholds and security evaluation. Do not tune on final held-out items.

## RD007: strict gateway comparison

For FreeLLMAPI pilots use `gated_score.py`, not the legacy descriptive scorer alone.
Prepare a schedule before inference: each task/run/model/variant/environment/cache-regime block must contain A, A+ and B, with `runtime_advanced: false` and `expected_route` equal to the exact provider/model identifier in `model`. Save the schedule independently and do not adjust it after observing results. `plan-example.json` is a placeholder, not an actual model inventory or sealed plan.

Each observation uses the same identity fields plus the existing status, answer and stage accounting. Add a `gateway` object with `cache_disabled_confirmed`, `compression_off_confirmed`, `accounting_complete`, and `attempts` (all actual gateway requests in the workflow). For each call capture HTTP status, non-secret routing headers, cache-hit state, measurement basis and provider-reported prompt/completion usage. See `gateway_guard.py` and the synthetic `test_gated_score.py` fixtures for the precise schema. Do not store authorization headers, keys, or confidential response bodies. If a no-fallback condition is independently established, record `no_fallback_confirmed: true`; otherwise missing fallback metadata stays unknown.

Run:

```
python -B pilot/gated_score.py pilot/answer-key.json pilot/plan-example.json pilot/records.json
```

Replace example schedule with the actual predeclared schedule before the pilot. All observed outcomes remain in the descriptive report; the clean diagnostic subset contains whole matched blocks only. Missing, unplanned, duplicate, contaminated or unreconciled records cannot silently become clean trials. Gateway gross token counts and call counts must reconcile with all workflow stages. Failed calls and incomplete records block schedule readiness, rather than disappearing from the denominator. This is intentionally conservative and may reject valid tasks with incomplete gateway telemetry or workflows that use other inference channels. A clean schedule is not a release gate pass, not proof of efficacy, and not an allowance-savings measurement. No live requests are made by this scorer.

## RD007: journaled offline execution harness

`harness.py` is a synchronous orchestration library, not a live inference client.
The trusted host must implement the executor, enforce per-call and per-trial
budgets and timeouts, isolate A/A+/B, and collect redacted gateway evidence.
No answer key is passed to the callback (this is not an OS sandbox). Keep the
answer key and journal outside the executing agent's accessible workspace.
The callback must not return secrets, authorization headers, or confidential data.

```python
from harness import Harness
# key, plan, tasks are loaded independently from the predeclared pilot inputs.
# execute(planned_identity, task_prompt) returns status, answer, measurement_basis,
# complete_accounting, stages and gateway as documented above. No identity overrides.
with Harness('pilot-run.db', key, plan, tasks, max_trials=len(plan)) as runner:
    report = runner.run(execute, limit=3)
```

The SQLite journal commits a claim before execution and a final record after
execution. It binds the plan, task prompts, answer key and trial ceiling to a
SHA-256 fingerprint. Completed trials are not rerun; reopening with modified
inputs fails. A crash between claim and record leaves a pending trial, visible
as an unresolved failure in reports; further execution is blocked rather than
risking duplicate inference. Preserve the database and investigate manually;
there is no automatic pending-claim recovery or retry. The fingerprint detects
input mismatch, not malicious edits to the journal. Keep journal access private.
Executor errors/timeouts or malformed records are retained as failures with
unknown accounting; exception messages are not stored. Actual executor calls,
permissions, model pinning, arm-specific prompting and elapsed-time enforcement
remain the responsibility of the host adapter. Elapsed milliseconds measure
callback wall time, not all setup or offline training costs. A trial ceiling
is not a token or monetary ceiling. The harness does not enforce provider limits.

## RD-007: independent raw-output scoring

Declare `"quality_mode":"raw"` on all three rows of each new matched block
before running it (use a fresh journal). The trusted adapter returns
`raw_answer` as the original text, without extracting JSON, stripping fences,
or normalizing fractions. `answer` remains available for old records but
cannot override the raw text. Never store private or sensitive responses.

- Public fraction tasks check both the reduced fraction syntax and numeric value.
- Public JSON tasks accept one JSON value, compare nested types and array order,
  ignore object key order, and reject duplicate keys, nonfinite values, Markdown,
  and surrounding commentary. Bounded parsing rejects oversized or deeply
  nested output. JSON numbers in the current key are integers.
- A malformed captured answer is a completed trial that scored zero; it is not
  a network failure. A completed trial without original text is separately
  listed as a missing capture and excluded from clean matched comparisons.
  Compatibility records still work, but matching cannot mix raw and legacy
  grading across completed arms in a block. Do not compare modes across blocks.
- The raw evaluator supports the current public smoke tasks, not open-ended
  prose or sealed holdouts. A clean schedule establishes consistency with the
  supplied evidence, not provider authenticity or model-quality improvement.

Run the repeatable local field exercise from the full candidate checkout:

```sh
python3 -B pilot/field_test.py
```

It creates temporary data only. It uses real subprocesses, path handling,
artifact validation, SQLite commits and an abrupt process exit. Its 108
benchmark observations use fixture text and fixture telemetry, never a model.

## RD-008 continuation

See `freellm_adapter.Adapter` for the optional mock-tested protocol layer. It
requires an explicitly approved caller-owned transport, origin and deadline.
The transport supplies a factual route attestation and must never follow
redirects or automatically retry. Do not infer cache or compression proof from
request headers alone. Missing evidence will fail the strict gate. Isolate raw
captures from confidential workloads; a raw answer is intentionally not edited.

`six_arm.design()` emits a reproducible A/A+/B/C/C+/D schedule from opaque item
IDs and content commitments, without distributing answers. `summarize()` keeps
missing and assisted outcomes distinct and separates grading modes. This is
not a released runner or a sealed dataset. Public expanded examples live in
`fixtures/expanded-public.json`; do not reuse them as private held-out cases.
An ordinal rubric must be scored by a human or an explicitly identified model
judge, never represented as deterministic ground truth.

Checkpoint safety: use `aroce.py ... checkpoint <patch> --if-revision N` for
stale-write protection. Use `--evidence-only` to append untrusted evidence
strings without changing privileged checkpoint fields. Test `prepare --focused-recall`
before making it part of a workload; the default retrieval behavior is unchanged.

### RD-009 exact evidence scope

For a known single word identifier, use `prepare TASK --evidence-id ID` or
`handoff QUERY --evidence-id ID`. Example identifiers: `casezel`, `ID_0042`.
Matches complete Unicode word tokens case-insensitively; it is not a structured
ID field, a fuzzy matcher, or an authorization boundary. No fallback to
unrelated evidence on a miss. Non-evidence recall and active memory are
unchanged. If no exact identifier is known, keep the existing recall modes.

### RD-010: blinded subjective scoring

Freeze subjective items with `six_arm.commitment({"prompt": "...", "rubric": "..."})`.
Keep a secret 32-byte session key and the sealed private map on the scoring host.
Export one packet per reviewer kind with `export_review`; send only its public
packet to the reviewer. The reviewer returns `batch`, `kind`, `packet_digest`,
an opaque `grader` ID and `grades`. Each grade contains a `label` and the boolean
fields `quality_pass` and `critical_pass`. Compute the digest with
`six_arm.commitment(packet)`. Verify all grades with `verify_grades`, then combine
trusted receipts with objective scores and non-completed trials with `report`.
Do not send answer keys, the schedule, the sealed map or session key to the
reviewer. Inspect free-text answers for identity clues. Seals do not establish
author identity or reviewer independence. Tests use scripted scores, not real
human or model judgments.
