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
