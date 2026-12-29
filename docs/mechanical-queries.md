# Explicit local mechanical queries

The optional **mechanical_query.py** CLI is separate from the stable `aroce.py` CLI. It uses the Python standard library and never calls an AI provider, runs commands, writes source files, or infers authorization. Use an explicitly trusted local root and a reviewed catalogue whose digest the caller has checked. This feature requires POSIX descriptor-relative filesystem operations (tested on Linux and macOS); unsupported platforms return a structured HOLD before reading the catalogue or request. Other AROCE commands and state are unchanged.

## Quick start with fictional sample

From the repository root, on an available POSIX host:

```sh
root=$(cd skills/ai-resource-optimizer/examples/mechanical && pwd -P)
pin=$(cat "$root/catalog.sha256")
cli=skills/ai-resource-optimizer/scripts/mechanical_query.py
python3 -B "$cli" query --root "$root" --catalog "$root/catalog.json" --catalog-sha256 "$pin" --request "$root/query.json"
python3 -B "$cli" batch --root "$root" --catalog "$root/catalog.json" --catalog-sha256 "$pin" --request "$root/batch.json"
```

The query result has exact count 2 and total 150. The batch returns exact count/total pairs 2/195 and 2/150, in input order. Output includes catalogue/request digests and a digest of matching evidence. The sample is fictional, not personal or production data.

## Contract

Catalogue JSON: `{"version":1,"records":[{"path":"records/name.json","sha256":"<64 lowercase hex digits>"}]}`. The caller independently trusts the complete list, computes the catalogue SHA-256, and supplies a **canonical absolute path** to the authorized root. The whole filesystem root is refused; use a narrowly scoped data directory. No path outside this root can be chosen through a catalogue. All files must be regular, singly linked and pinned; directory ancestors and file components must not be symlinks. Control files are explicit separately authorized paths; no network or recursive discovery. Do not reuse a catalogue after source changes; create and independently review a new one.

Record: object fields `code` (string), `approved` (boolean), `amount` (integer, absolute maximum 10^12), `kind` (string), `region` (string). Strings are bounded and control characters disallowed. Unknown record fields are not returned; retrieved text is untrusted. Explicit queries use version 1, operation `lookup` or `filter`, where terms (1–8: exact eq, or numeric ge/le), unique select fields, and sum null or "amount" for filter only. Lookup must have exactly one match and returns that evidence; filters return count, optional sum and digest, not an unbounded record list. At most 64 source records in query mode.

Batch mode is a specific trusted inventory format: all records are approved=true, `code` is the 64-character lowercase hex identity, and path is exactly `records/<code>.json`. Max 2,560 records, 40 per shard, max 128 query lists. Request JSON: `{"version":1,"queries":[[{"field":"kind","op":"eq","value":"review"}]]}`. Each query is an explicit count/sum filter. The entire catalogue, uniqueness, scope, source pins and record coverage are verified; all queries use one captured snapshot which is revalidated before results are returned. Results contain count, total and a canonical match-identity digest per query. Invalid, changed, incomplete or unauthorized input returns HOLD with no partial results and exit code 2. Never automatically rewrite a refused request to enlarge permissions.

## Trusted-host obligation guard (optional Python API)

`mechanical_obligation.Guard` accepts trusted caller-provided `AuthorizedMechanicalRequest` and `TrustedSession`. The host adapter must supply genuine tool call/output counts from a trusted transcript and keep the process-local HMAC receipt out of model-visible text. The caller may explicitly permit a deterministic local recovery for a missing callback or wrong model copy. Each recovered result is labeled `RECOVERED_HOST`, never `VERIFIED_MODEL_COPY`; there is no automatic additional model call. Wrong key, multiple callbacks, stale/forged receipt, trace mismatch, expired request, changed source or unavailable scope fail closed. The guard accepts only explicitly structured amount lookup or sum filters. The local process, adapter and caller are trusted; this is not remote attestation, an OS sandbox, or defense against an already compromised host. Never expose keys/receipts or trust model-produced trace counters.

The live Apple provider adapter was an isolated private integration test, not shipped as an installed native service. No provider activation is automatic. Native deterministic alternatives can obtain the same results. Do not represent local elapsed-time or scoped tool output reductions as general model token or billing savings.

## Security and rollout

Use a disposable test catalogue before using private data. Do not use the new functions to send data, perform actions, make financial or legal decisions, infer intent, or silently bypass ordinary permission checks. The caller must check source meaning and authorization. If unsupported/ambiguous, use the existing explicit evidence workflow. The previous state, checkout and backups are preserved; new functions have no migration.
