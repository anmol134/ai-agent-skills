# AROCE v0.5.0-rc.2 — AI Agent Skills

Local-first, bounded context retrieval and recoverable execution. See [release notes](RELEASE_NOTES.md) for version-specific scope and [measured benchmarks](docs/v0.4.0-benchmarks.md).

**Historical RC1 qualification:** the existing stable local core was retained unchanged. New optional POSIX mechanical queries verify caller-pinned data and compute exact results without model calls. [Mechanical workflow](docs/mechanical-queries.md). The exact implementation passed 1,611 tests across Linux 3.12 and macOS 3.11/3.12 (9 expected skips), plus 63 field checks. Those figures concern RC1; hosted RC2 and native platform qualification remain separate. Do not infer general provider savings.

**RC2 optional experiment:** Explicit POSIX-only compact exact Python/JSON projections through `ax.py` and a local opt-in `ax` wrapper. The original CLI, installer, defaults, state and source engines are unchanged. No global alias, provider, automatically active integration, or general token-savings claim. See [compact exact projection](docs/compact-exact.md). This private candidate requires qualification on its exact file set before public publication.

Repeatedly reading whole project files and rerunning finished jobs consumes context and local compute. The first skill, **ai-resource-optimizer** (AROCE), gives an agent a local queue, validated artifacts and a durable handoff so it can resume work from evidence it already collected.

## Try it locally / Share feedback

Start with the [disposable local trial](docs/try-aroce-v040.md) on macOS or Linux using CPython 3.11 or 3.12. It takes about two minutes once Python and the verified release ZIP are available, uses synthetic files, and requires no model account or API key.

If the trial helps or a step is unclear, [share optional feedback](https://github.com/anmol134/ai-agent-skills/issues/new/choose) using a synthetic or redacted example. Keep private state, logs and credentials on your device; report potential vulnerabilities via [SECURITY.md](SECURITY.md).

## Installation

Use CPython 3.11 or 3.12. On macOS or Linux run the following from this checkout. On Windows use `python scripts/install.py` or the [PowerShell instructions](docs/installation.md).

```sh
python3 scripts/install.py
```

Installation registers this checkout as a user skill. Keep the checkout in place. For a disposable catalog, pass `--skills-dir ./trial-skills` to both installation and removal. Uninstall with `python3 scripts/uninstall.py`. The local CLI also runs directly from the checkout. [Installation details](docs/installation.md)

## Quick start

```sh
export AROCE_MODE=ECO
cli=skills/ai-resource-optimizer/scripts/aroce.py
project=examples/notes
python3 "$cli" -p "$project" submit skills/ai-resource-optimizer/examples/jobs.json
python3 "$cli" -p "$project" run
python3 "$cli" -p "$project" resume
```

The demo records the byte size of the sample README and leaves an editorial task for review. Run it again to see a validated cache hit. The built-in operation takes no command or path argument. It examines metadata for a regular, singly linked README in the selected project.

## Features and commands

| Goal | Command after `python3 "$cli" -p "$project"` |
|---|---|
| Resume with active project memory or recall matching records | `handoff`, `handoff "windows junction"` |
| Index evidence and retrieve part of a file | `index README.md`, then `read README.md 1 3` |
| Retrieve known scalar JSON fields | `inspect-json result.json /status /tests/0/name` |
| Map Python declarations or retrieve exact symbol lines | `inspect-python module.py --outline --limit 12`, then `inspect-python module.py Class.method` |
| Rank passages across selected files | `search notebook README.md`; expand with `--full` |
| Read captured output or inspect local capabilities | `log-range JOB 0`, `profile` |
| Inspect a queued recipe and its results | `show inspect` and `status` |
| Persist or recover a handoff | `checkpoint skills/ai-resource-optimizer/examples/checkpoint.json` and `resume` |
| Create a verified snapshot | `backup ../notes-snapshot` into a new directory |
| Inspect local workload budgets | `usage` |
| Continue independent jobs while AI work waits | `--mode CONTINUITY run` |

Use a project path, or define local aliases through AROCE_PROJECTS. Keep per-project state outside the checkout with AROCE_STATE. [Worked examples](docs/usage.md)

## Architecture

The CLI maps a project to a SQLite database containing its queue, dependency graph, checkpoints, evidence index and usage events. The built-in demo writes a content-addressed size report. For explicitly trusted command jobs, the runner stages declared inputs in a new working directory. A local supervisor enforces subprocess timeouts. The runner validates declared outputs, stores their hashes and records status so interrupted jobs can resume. Codex provider-status queries are optional.

v0.2.0 adds ranked passages and expandable command logs. In a three-file fixture, cold and repeat retrieval together returned 2,700 serialized bytes versus 17,733 with v0.1.0 (84.77% fewer). Both retrieved the three required constraints. That historical benchmark measured bytes, not tokens or provider allowance. [Benchmark details](docs/benchmarks.md) · [Migration](docs/installation.md)

## Historical v0.4.0 verification and benchmarks

Linux x86_64 (Python 3.11.18 and 3.12.16): 448/450 (two expected archive/platform skips); native Apple Silicon: 449/450 (one expected Windows-only skip); native Windows x64: 450/450, no skips (same runtime, preceding test fixture revision; final fixture refinement not rerun on Windows). All four platform/interpreter checks ran 21/21 field checks. [Release scope and limitations](RELEASE_NOTES.md). Across 18 selected exact retrieval tasks, 18/18 complete, 4,762 visible input tokens versus Context Mode exact executor 6,699 and full source 37,038. Offline tokenizer counts only; not billed provider usage. [Methods and tradeoffs](docs/v0.4.0-benchmarks.md).

## Historical benchmark evidence (earlier versions)

**Verified:** repeated evidence-retrieval data size fell **95.59%**, from 146,248 to 6,454 bytes. Both strategies retrieved the same requested first lines across 16 files in five projects, twice, with matching evidence digests. The consumer retained its initial results for repeat requests. Both strategies ran locally with zero model calls.

[Hosted CI for v0.1.0](https://github.com/anmol134/ai-agent-skills/actions/runs/48980304578) passed on macOS and Ubuntu with Python 3.11 and 3.12. Actual provider allowance savings and local LLM routing remain unverified. [Benchmark methodology and limitations](docs/benchmarks.md)

## Historical platform evidence (v0.2.1), security and limitations

All six jobs passed in the [v0.2.1 candidate CI run](https://github.com/anmol134/ai-agent-skills/actions/runs/49070267588). Counts below are per interpreter.

| Native runner | CPython versions | Regression results |
|---|---|---|
| Windows x64, build 26100 | 3.11.9 and 3.12.10 | 25 passed, plus PowerShell registration and removal |
| macOS 26.7.3 arm64 | 3.11.9 and 3.12.10 | 24 passed, one Windows-only check skipped |
| Ubuntu x86_64 | 3.11.18 and 3.12.16 | 24 passed, one Windows-only check skipped |

WSL, Windows and Linux ARM64, and native Windows Codex integration remain untested. Windows evidence roots require a local drive. See the [installation and rollback guide](docs/installation.md).

Git is required for custom command jobs. Codex CLI authentication is required for live provider status.

**User-supplied commands run with your account's filesystem and network permissions.** Review the exact stored recipe with `show JOB`, including its program, scripts and dependencies. Only authorize reviewed jobs with `run --trust-command JOB`. Use a disposable isolated environment for unfamiliar code. Keep state, backups and logs private. The trust flag applies to the current run. Local budgets depend on caller participation. [Security policy](SECURITY.md)

## Contributing

Propose a focused change, document provenance and run the offline regression suite. Contributions must include synthetic fixtures and identify third-party material. [Contribution guide](CONTRIBUTING.md) · [MIT license](LICENSE) · [v0.2.0 release notes](docs/release-v0.2.0.md)

## Development roadmap

v0.3.0 consolidated cognitive memory, task preparation and model advice. v0.4.0 adds exact stateless source projections without changing default search or enabling model-dependent automation. v0.5.0-rc.1 introduces explicit deterministic mechanical queries and a guarded local result API; broader research and environmental intelligence remains in development. Planned milestones include v0.8.0 for autonomous and hybrid intelligence, and v1.0.0 for the complete cognitive architecture. Internal checkpoints support development between releases. Critical security fixes can ship independently.
