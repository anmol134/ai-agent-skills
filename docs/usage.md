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
