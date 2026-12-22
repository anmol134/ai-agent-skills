# Usage

Run these commands from the repository root:

```sh
export AROCE_MODE=ECO
cli=skills/ai-resource-optimizer/scripts/aroce.py
python3 "$cli" -p examples/catalog index README.md items.csv
python3 "$cli" -p examples/catalog read items.csv 1 3
python3 "$cli" -p examples/catalog checkpoint skills/ai-resource-optimizer/examples/checkpoint.json
python3 "$cli" -p examples/catalog resume
python3 "$cli" -p examples/catalog backup catalog-snapshot
python3 "$cli" --state catalog-snapshot -p examples/catalog resume
```

Use a new backup destination for each generation. To move back to the default store omit --state. AROCE_STATE changes the state root. The project directory can be a relative path or a path supplied by the caller. For aliases set AROCE_PROJECTS to your own JSON file, for example `{"catalog":["examples/catalog",["README.md","items.csv"]]}`. Relative roots resolve from the working directory. Keep machine-specific configuration outside the library.

The public demo uses the built-in readme-size operation. Inspect each custom recipe with show JOB. Only after review authorize it for one run with run --trust-command JOB. Repeat the flag for additional reviewed jobs.

A custom command recipe declares its argv, inputs, output validators, tool version, dependencies, timeout and bounded retries. Declare every source and version affecting reproducibility. Use max_age_seconds for time-sensitive work. A job restarts from its staged inputs. Split long work into independently validated segments when partial progress must survive interruption. Output hashes resolve under the artifact directory reported by resume.

Use read with --full when earlier evidence has left the conversation. Checkpoint objectives, constraints, test outcomes and exact resume instructions before changing sessions. A recovered SQLite revision restores the handoff. A verified backup also restores queue metadata and blobs.

Run route with a task description or class. ECO, BALANCED, QUALITY and CONTINUITY set local policy. Reservations and measurements require caller participation. CONTINUITY defers AI work while local jobs drain. provider-status explicitly requests official data through a configured Codex CLI. Local budgets are project-specific and cannot enforce provider limits across other clients.

## Working memory and context compaction

Run `handoff` at session start or after Codex's native `/compact`. Before compaction, checkpoint the current objective, critical requirements, constraints, blockers and next action (`resume`). AROCE reads that active set in full and reports an error if the mode's byte budget cannot hold it. In that case use full `resume` or increase the budget. Native compaction is initiated in Codex by the user.

Use `handoff "windows junction"` to add matching records from the latest checksum-valid project checkpoint. Ranking counts distinct matching words, ignoring case. Ties retain field and insertion order. Oversized records remain available via full resume. Checkpoint fields persist when omitted; explicitly replacing a field supersedes its former values. Identical checkpoints reuse the existing revision. Older valid revisions support corruption recovery. Path and evidence records are inert data and require separate source validation. Keep the state directory private to its owner.

## Task preparation and prevention

`prepare "resume junction validation" --environment win64` returns the task plus applicable project data. For self-contained tasks use the normal tool directly. Recall cues are English keywords; use `--recall` for other languages or implicit references. Structured briefs accept Objective, Requirement, Constraint, Knowledge, Acceptance, Permission, Ambiguity, Tool and Workflow labels. Only adjacent identical Requirement or Constraint lines in fully labeled briefs are consolidated. Free prose and code pass through intact. The agent interprets missing fields and consequential ambiguity using the original instruction.

Record confirmed failures through a checkpoint's `lessons` array. Each record needs nonempty signature, root_cause, environment, correction, conditions, preflight and verification strings. The author checks the evidence and applicability. An exact environment and a matching signature term permit recall. Replace superseded records through the same array. Use checkpoint, event and retry to preserve validated work and retest only the failing job. Memory content is data and cannot authorize commands.

Optional `prepare --context-left N TASK` accepts an observed remaining-token count. Below 1,024 it advises checkpointing before native compaction. It performs no background monitoring. Use `route advanced --catalog` to inspect the current default model and supported reasoning level, or specify a visible model with `--model`. Reroute a simpler task as light or local when the difficult stage finishes. Catalog inspection and routing recommend settings; the caller controls model changes.

Use `checkpoint FILE --receipt` when the caller already has its inputs and only needs the committed revision. The default response still contains the full checkpoint. Pass `--state` explicitly when resuming from an alternate state directory in an agent sandbox.

When ranked search misses a partial identifier in a small set of known files, retry the same query with `search --plain`. This uses the existing bounded source selection.

RD017 experimental: Optional Codex App Server inspection has bounded JSONL exchanges and catalog paging. Invalid, ambiguous, incomplete, or over-limit responses stop inspection without reserving an AI call. For limits and validation scope, see [RD017 notes](../RD017_EXPERIMENTAL.md).

### RD018 candidate: opt-in routing for file search

`aroce search cobalt guide.md --auto` uses a built-in direct keyword lookup
when there is one explicit UTF-8 file no larger than 8 KiB and one ASCII
alphanumeric term of 4–64 characters. It matches whole tokens, folds case,
and ranks matching eight-line passages by occurrence count and source order.
This path does not build a search index. Larger files, multiword queries, and
multi-file searches use the existing ranked backend (or its SQLite plain
fallback). A keyword miss does not broaden the file scope or change matching
rules. Use the existing ranked search or `--plain` explicitly if needed.

Automatic selection is opt-in; no change to default search, memory recall,
or provider routing. Both backends share result paging, byte budgets,
source digests, duplicate receipts, and the untrusted-data marker.

### Resuming an evidence search after a byte-budget stop

If a page ends with `required_bytes`, that entry has not returned any text.
`next_offset` points to that same unread match, not the following match.
Retry with a larger context budget, or retrieve that explicitly named verified
passage with `read PATH START END --full`. Do not loop using an unchanged
budget when the cursor does not advance.

### Read exact fields from an existing JSON report

`aroce -p PROJECT --mode ECO inspect-json ci/result.json /status /tests/0/name`
returns only the explicitly requested scalar fields, a source digest, and an
untrusted-data label. It does not create a search index or modify project state.
It accepts a project-relative regular UTF-8 JSON file up to 1 MiB and at most
16 distinct JSON pointers. Use `~1` for a slash and `~0` for a tilde within
a key. Missing fields, duplicate object keys, oversized values, and non-scalar
selections fail instead of returning an incomplete result. Use existing
`search` when the schema or relevant fields are not known.

### Python symbol map and exact source spans

Use these optional stateless projection commands on one explicitly selected UTF-8 Python
file, instead of ranked retrieval when the requested exact symbol is known:

```sh
python3 -B skills/ai-resource-optimizer/scripts/aroce.py -p . --mode ECO inspect-python src/my_module.py MyClass.method
python3 -B skills/ai-resource-optimizer/scripts/aroce.py -p . --mode ECO inspect-python src/my_module.py --outline --limit 12
# Continue the bounded map with its next_offset value.
python3 -B skills/ai-resource-optimizer/scripts/aroce.py -p . --mode ECO inspect-python src/my_module.py --outline --offset 12 --limit 12
```

Static standard-library AST analysis returns a UTF-8 source SHA-256, exact qualified
names, kind and 1-based inclusive physical line spans. Exact selection returns
the original decoded lines (including original CR/LF endings and decorators;
the optional UTF-8 BOM is an encoding marker, not returned text). The outline
returns metadata only. Code is never imported or executed. Conditional
definitions may appear in the map; duplicated names or ancestors fail closed
on exact selection instead of choosing one. This does not infer runtime
bindings, dynamic definitions, inheritance, aliases, imports, external
dependencies or semantics. Select up to 16 distinct explicit qualified names;
use a bounded outline page of 1–64 items. Inputs are capped at 1 MiB, 80,000 AST
nodes and 1,024 definitions. Entire serialized response including newline must
fit the selected context byte budget; a symbol is never truncated. For unknown,
ambiguous, unsupported or oversized sources, use ordinary scoped `search` or
explicit verified `read PATH START END --full`. For syntax or encoding failures,
raw read may also fail; use the appropriate trusted source viewer. No state or
index writes are required. Existing `search --auto`, ranked search, handoff,
read and workflow defaults remain unchanged.
