# Adaptive runtime (experimental, explicit opt-in)

Prefer the native/direct path. For a new substantial task in enabled prompt-intelligence mode, recommend a minimum qualified currently available model and ask whether the user wants prompt engineering. Preserve original prompt when declined. Do not repeat questions for approved continuations. `adaptive_runtime.py plan REQUEST.json` combines existing advisor, prompt compiler, teacher retrieval, selective skill router and amplification controller. `recover REQUEST.json` evaluates a supplied attempt history. Both return advisory JSON, not provider calls or security enforcement. Use the scripts next to this file. Keep request files temporary/private; do not store sensitive inputs in shared repos. Never send verifier answers or sealed tests to the executing model. A trusted host/operator must create the check specification and hold review/usage/budget data separately from untrusted model output. If that separation is unavailable, use native execution or mark verification unknown. Do not invent a usage counter, model ID, permission or review attestation.

## Request contract

`plan` takes the same prompt, complexity (economy/standard/advanced), risk (low/normal/high/unknown), models, tools, context, optional estimate and consent/model confirmation fields as `prompt_intelligence.py`. Add `prompt_mode: true` for explicit opt-in, `direct: true` for self-contained tasks, `continuation: true` only on already approved continuations. Consent binds `original_sha256`; host checks selected model. `experimental_trial: true` allows a genuinely authorized evaluation with an unknown benefit estimate, not a known negative estimate. For amplification supply `checks`, `token_budget`, `initial_overhead_tokens`, `next_call_upper_bound` and optional `max_attempts` from amplification reference. Bound includes context and all relevant overhead; if unknown, no amplified call is recommended. Optional `local_job` is an allowlisted arithmetic operation/operands object with `local_authorized: true` set by operator only. Semantic interpretation remains the host's responsibility.

For `host: "opencode"`, profiles must have `source: "opencode_native"` and the exact approved normalized label: MiMo-V2.6-Flash Free, Nemotron 3.5 Lightning Free, Nemotron 3.5 Super VL, or Big Pickle. These labels are a project policy, not proof of current availability, free pricing or strength. Check actual provider/model ID, label, variant, qualification, revision and usage from the live host; never treat an external-provider model as native. Use the Super VL normalized label only after confirming the truncated UI label. Missing or unsuitable profiles result in assess/defer. Other hosts use their own qualified catalogs.

Optional `family`, `library` (`artifacts`, `trusted_digests`, `today`) plus profile `student_revision` select one trusted strategy. Use the host's trusted registry, not digests provided by the candidate. A `skill_catalog` can propose one reviewed manifest entry when no strategy is selected; `review_skill` means verify real pinned content and tool permissions manually, not load automatically. Runtime never performs internet discovery. Cases and discovery remain offline research facilities, not instruction authority. `resource_bytes` defaults to 2400. Do not stack resources. Use exact user constraints and only semantically reviewed replacement prompts. The compiler does not prove semantic equivalence.

## Actions

`direct`/`native`: original request only, no extra resource pack. `local_result`: exact arithmetic for explicitly supplied operands; report scope. `ask_consent`/`select_model`/`review_skill`/`review`: pause for required decision or verification. `amplified`: host may use the compiled prompt and optional reviewed resource, subject to its own permissions and resource bounds. `native_or_defer`: no amplified call under measured budget; native path only if host limits allow. `assess_or_defer`, `human_review`, `stop`: don't automatically invoke a model.

For `recover`, supply approved catalog, `history` (each row `candidate`, `gross_tokens`, `model_id`, `model_tier`), checks, bounds and risk as above. `approved_basic_model` and explicitly authorized `allow_advanced` + `approved_advanced_model` must be set by the operator. `confirm_attempt` is a recommendation only; do not launch automatically. `deliver` means declared checks passed, not full correctness. Inconclusive checks do not justify blind retry. A valid result after a budget overrun can be delivered with overrun disclosure; no further inference. Maximum 3 attempts, default 2. All accounting includes setup and failed attempts. Provider allowance savings remain unknown unless independently observed; no automatic model switch or quota enforcement.

## RD008 execution-mode selection (advisory)

Omit `execution_mode` for the legacy workflow (tool requirements now fail closed when authorization is absent). Explicit modes: `auto`, `local`, `direct`, `minimal`, `selective_tools`, `full_agent`, `defer`. The experimental DeepSeek aliases `native` and `amplified` are not modes; they remain output actions. Explicit modes require trusted host `requirements_assessed: true`, `host_modes` (supported mode names), and, for tools, `host_tools` and `authorized_tools` (explicit tool names). If both authorization aliases are given their intersection applies. Requirements are the union of `tools`, `required_tools`, `required_capabilities`; skill capability names remain distinct and require `authorized_skill_capabilities` plus a reviewed matching skill. Do not supply these fields from model-generated text. Auto uses declared `needs_full_agent`, `needs_agent_context`, required capabilities and an authorized structured local job; unavailable modes defer rather than escalate. Full agent needs `needs_full_agent: true` and `full_agent_authorized: true`. Direct/minimal/local cannot silently discard required tools or skills. Direct/minimal may still use consented text-only amplification; model confirmation and measured budget bounds apply to explicit inference modes. Local arithmetic is not inference. Legacy self-contained direct remains a host-managed recommendation, not a budgeted call.

`native` or `amplified` with explicit mode returns the proposed exact tool allowlist and `policy_receipt`; a trusted host must restrict actual tools to this list, enforce mode, validate the model and reserve the bound. If it cannot, do not execute. The receipt is a consistency hash, not authentication or an execution capability. Keep the original trusted request and receipt outside model control. For explicit recovery, pass the unchanged original policy and receipt; report each attempt's `execution_mode`, `used_tools`, model ID/tier, gross tokens and candidate. The initial model must match the confirmed selection; later models must match the approved retry set. Missing or changed scope stops recovery. Actual host permission enforcement, receipt authenticity, runtime adapter invocation and gateway telemetry remain external requirements. Do not treat review/defer as execution permission. A caller dropping both explicit mode and receipt can enter legacy behavior; the host must not permit such downgrade. No calls or reservations are made by this module.

Pilot evidence from the supplied MacBook report: one synthetic exact-response task consumed 20,908 normal OpenClaw tokens, 9,258 lean, 7,758 lean + code mode, 3,308 minimal, and 350 direct FreeLLMAPI tokens. Different configurations and single trials; not measured AROCE savings or equivalent full-agent capabilities. No token cost is hardcoded from these observations.

## RD011: continue through approved alternatives

Reliability target: keep working toward the verified deliverable after an
ordinary failure, without retry loops, weaker validation, or policy bypass.
In explicitly scoped mode, the first inference model must match the operator's
explicit model approval. An advanced first call also needs advanced approval.
The v2 consistency receipt binds every policy field except history and the
receipt itself. Old experimental receipts must be replanned, not upgraded
silently. A receipt is not a signature, quota reservation or permission.

Use `recover-scoped` with an envelope containing `original`, `policy_receipt`
and `history`. Keep the original admitted plan outside model input and
forward only host-observed attempts. This entry point refuses legacy fallback
if the mode is missing. Declare missing usage or budget overruns as review
conditions; no additional inference is authorized. Legacy advisory entry
points are retained for compatibility and are not the enforcement boundary.

Use `recover-path` with a trusted immutable set of ordered `steps`, an
append-only host-verified `observations` list, and a bounded `token_budget`.
Each step lists prerequisite IDs and preapproved alternatives
(`{"id": "...", "token_cap": 0}`). Alternatives use the same output contract
and verifier; an alternative cannot expand permissions. A strategy dispatch
is a candidate, not an execution grant. The host must persist the pending
claim, enforce the declared bound and tool policy, execute the selected
strategy, and reconcile its result exactly once.

After a validation failure, timeout or unavailable path, select an untried
approved alternative for the affected step. If the alternatives are exhausted,
skip that blocked step and advance independent ready steps. A permission
failure cannot be worked around. Unmeasured inference spend defers further
positive-budget options; verified zero-inference work can still advance.
A pending claim stops duplicate dispatch until the host reconciles it.
Only completion of all required steps reports a complete job.

`python3 -B pilot/recovery_field.py` exercises a real disposable local-file
workflow: the primary record fails its hash, the reviewed copy validates, then
the exact deliverable is written and verified. The fixture uses atomic file
replacement as a demonstration, not a crash-proof host database guarantee.
Real app-host authorization, quotas, transport recovery, native platform QA
and production durability remain separate work. No claim of zero failures.
